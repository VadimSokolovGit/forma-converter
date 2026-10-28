"""Conversion pipeline and completion; queue state lives in JobStore."""

import logging
import shutil
import time
from pathlib import Path

from app.converters import pdf, worker
from app.errors import ConversionError
from app.execution import Cancelled, check_cancelled, task_context
from app.failure import describe
from app.formats import IMAGES, engine_for
from app.input_progress import InputTracker, finish_inputs
from app.local_files import check_admission, validate_originals
from app.models import InputFailure, Options, OutputFile

logger = logging.getLogger(__name__)


class JobExecution:
    def _process(
        self, identifier: str, sources: list[Path], names: list[str], target: str, options: Options
    ) -> None:
        with task_context(self._events[identifier]):
            try:
                self._execute(identifier, sources, names, target, options)
            except Cancelled:
                self._finish_cancel(identifier)

    def _execute(
        self, identifier: str, sources: list[Path], names: list[str], target: str, options: Options
    ) -> None:
        folder = self.root / identifier
        work = folder / "work"
        destination = folder / "output"
        outputs = []
        warnings = []
        tracker = InputTracker(self, identifier)
        try:
            check_cancelled()
            local = self.jobs[identifier].local_input
            if local:
                check_admission(self._local_records(identifier), names, target, options, self.root)
            self.update(
                identifier,
                status="running",
                phase="preparing",
                started_at=time.time(),
                message="Подготавливаем файлы",
                progress=2,
            )
            work.mkdir()
            destination.mkdir()
            items = []
            for index, (source, name) in enumerate(zip(sources, names, strict=True)):
                working = work / str(index)
                working.mkdir()
                items.append((source, working / f"{Path(name).stem}.{target}"))

            def on_progress(value):
                if value.get("warning"):
                    warnings.append(value["warning"])
                    return
                index = max(0, min(len(sources) - 1, value.get("index", 0)))
                fraction = value.get("fraction")
                completed = max(0, min(1, fraction)) if fraction is not None else 0
                changes = dict(
                    message=f"Файл {index + 1}/{len(sources)} · {value['detail']}",
                    phase="converting",
                    progress_indeterminate=fraction is None,
                    progress=5 + int(value.get("overall", (index + completed) / len(sources)) * 80),
                )
                tracker.record(value, **changes)

            converted = worker.convert_many(items, target, options, on_progress)
            failures = [InputFailure.model_validate(item) for item in getattr(converted, "failures", [])]
            if not converted and failures:
                self.update(identifier, failures=failures)
                first = failures[0]
                raise worker.WorkerError(dict(message=first.message, action=first.action, code=first.code))
            if local:
                validate_originals(self._local_records(identifier))
            for source in sources:
                engine = engine_for(source.suffix[1:], target) if options.operation == "convert" else None
                if engine in ("markup", "ebooks"):
                    warnings.append(
                        "Структура и текст преобразованы. Сложные стили, интерактивные элементы "
                        "и внешние ресурсы могут не сохраниться. Книги с DRM не поддерживаются."
                    )
                if source.suffix[1:] == "svg":
                    warnings.append("SVG растеризуется. Обратная векторизация изображений не выполняется.")
                if engine in ("document", "spreadsheet", "presentation"):
                    warnings.append(
                        "Office: сложная вёрстка и отсутствующие шрифты могут изменить внешний вид."
                    )
                if source.suffix == ".pdf" and target == "docx":
                    warnings.append(
                        "PDF → DOCX: восстановлены текст, таблицы и изображения. "
                        "Сложная вёрстка и шрифты могут отличаться. "
                        "На сканах OCR восстанавливает редактируемый текст."
                    )
                if engine == "ocr" or (
                    source.suffix == ".pdf" and target in ("txt", "docx") and options.ocr_mode != "off"
                ):
                    warnings.append(
                        "OCR: проверьте имена, числа и мелкий текст; возможны ошибки распознавания."
                    )
                if source.suffix == ".xlsx" and target in ("csv", "tsv", "json"):
                    warnings.append(
                        "Экспортированы выбранные листы. Формулы заменяются сохранёнными значениями; "
                        "для пересчёта сначала откройте и сохраните книгу в Excel или LibreOffice."
                    )
                if source.suffix[1:] in ("gif", "webp", "tif", "tiff", "avif", "heic", "heif"):
                    if target not in ("gif", "webp", "tiff", "pdf"):
                        warnings.append(
                            "Для статического формата сохраняется только первый кадр или страница."
                        )
            if options.merge:
                check_cancelled()
                self.update(
                    identifier,
                    message="Объединяем PDF",
                    phase="merging",
                    progress=88,
                    progress_indeterminate=True,
                )
                merged = work / "Объединённый документ.pdf"
                pdf.merge(converted, merged)
                converted = [merged]
            for index, path in enumerate(converted):
                check_cancelled()
                if not path.is_file() or not path.stat().st_size:
                    raise ConversionError("Движок создал пустой файл.")
                source_index = int(path.parent.name) if path.parent.name.isdigit() else None
                siblings = [p for p in converted if p.parent == path.parent]
                source_page = (
                    siblings.index(path)
                    if source_index is not None
                    and sources[source_index].suffix.lower() == ".pdf"
                    and target in IMAGES
                    else None
                )
                item = OutputFile(
                    id=f"{index:04d}",
                    name=path.name,
                    size=path.stat().st_size,
                    source_index=source_index,
                    source_page=source_page,
                )
                path.replace(self.file_path(identifier, item))
                outputs.append(item)
            final_state = dict(
                status="partial" if failures else "done",
                progress=100,
                message=f"Готово: {len(sources) - len(failures)} из {len(sources)}; ошибки: {len(failures)}"
                if failures
                else "Готово к скачиванию",
                failures=failures,
                outputs=outputs,
                warnings=list(dict.fromkeys(warnings)),
                phase="done",
                output_size=sum(item.size for item in outputs),
                progress_indeterminate=False,
            )
        except Cancelled:
            raise
        except Exception as exc:
            logger.exception("Conversion failed for job %s", identifier)
            failure = exc.failure if isinstance(exc, worker.WorkerError) else describe(exc)
            final_state = dict(
                status="failed",
                phase="failed",
                message="Не удалось конвертировать",
                error=failure["message"],
                error_action=failure["action"],
                error_code=failure["code"],
                progress_indeterminate=False,
            )
            shutil.rmtree(destination, ignore_errors=True)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if final_state["status"] in ("done", "partial") and self.on_completed:
            try:
                # Пока копируются постоянные результаты, задание остаётся running.
                # Поэтому закрытие приложения дожидается и автосохранения.
                check_cancelled()
                self.update(identifier, phase="saving", message="Сохраняем результаты в папку", progress=98)
                self.on_completed(self.get(identifier).model_copy(update=final_state))
            except Cancelled:
                raise
            except Exception:
                logger.exception("Result completion handler failed for %s", identifier)
        check_cancelled()
        if final_state["status"] in ("done", "partial"):
            visual = target in (*IMAGES, "pdf") and any(
                Path(name).suffix.lower()[1:] in (*IMAGES, "pdf") for name in names
            )
            if (visual or final_state["status"] == "partial") and not local:
                self.update(identifier, input_retained=True)
                final_state["input_retained"] = self._retain_retry(identifier)
                if final_state["status"] == "partial":
                    final_state["retry_available"] = final_state["input_retained"]
            else:
                shutil.rmtree(folder / "input", ignore_errors=True)
                if final_state["status"] == "partial":
                    final_state["retry_available"] = self._retain_retry(identifier)
        else:
            final_state["retry_available"] = self._retain_retry(identifier)
        final_state["finished_at"] = time.time()
        snapshot = self.get(identifier).model_copy(update=final_state)
        final_state["input_progress"] = finish_inputs(snapshot)
        self.update(identifier, **final_state)
