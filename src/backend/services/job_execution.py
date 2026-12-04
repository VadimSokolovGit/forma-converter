"""Conversion and completion scenarios over explicit engine, IO and clock ports."""

import logging
from pathlib import Path

from domain.conversion_results import WorkerError
from domain.errors import Cancelled, ConversionError
from domain.failure import describe
from domain.formats import IMAGES, SQLITE, engine_for
from domain.input_files import ConversionInput
from domain.input_progress import finish_inputs
from domain.models import InputFailure, Options, OutputFile
from domain.notices import pack_warnings, warning_record

from services.input_progress import InputTracker
from services.local_inputs import LocalInputsService
from services.ports import Clock, ConversionEngine, ExecutionContext, FileSystem, JobRepository, PdfMerger

logger = logging.getLogger(__name__)


class JobExecution:
    def __init__(
        self,
        repository: JobRepository,
        event_for,
        completion_handler,
        *,
        files: FileSystem,
        clock: Clock,
        engine: ConversionEngine,
        cancellation: ExecutionContext,
        merger: PdfMerger,
        local_inputs: LocalInputsService,
    ):
        self.files, self.clock = files, clock
        self.engine, self.cancellation, self.merger = engine, cancellation, merger
        self.local_inputs = local_inputs
        self.repository = repository
        self.event_for = event_for
        self.completion_handler = completion_handler

    @property
    def on_completed(self):
        return self.completion_handler()

    def _process(
        self, identifier: str, sources: list[Path], names: list[str], target: str, options: Options
    ) -> None:
        with self.cancellation.task_context(self.event_for(identifier)):
            try:
                self._execute(identifier, sources, names, target, options)
            except Cancelled:
                self._finish_cancel(identifier)

    def _execute(
        self, identifier: str, sources: list[Path], names: list[str], target: str, options: Options
    ) -> None:
        folder = self.repository.root / identifier
        work = folder / "work"
        destination = folder / "output"
        outputs = []
        warnings = []

        def add_warning(message, *, code=None, parameters=None, index=None):
            warnings.append(warning_record(message, code=code, parameters=parameters, index=index))

        tracker = InputTracker(self.repository, identifier, clock=self.clock)
        try:
            self.cancellation.check_cancelled()
            local = self.repository.jobs[identifier].local_input
            if local:
                self.local_inputs.check_admission(
                    self.repository._local_records(identifier), names, target, options, self.repository.root
                )
            self.repository.update(
                identifier,
                status="running",
                phase="preparing",
                started_at=self.clock.time(),
                message="Подготавливаем файлы",
                message_info={"code": "job_preparing", "parameters": {}},
                progress=2,
            )
            self.files.mkdir(work)
            self.files.mkdir(destination)
            items = []
            for index, (source, name) in enumerate(zip(sources, names, strict=True)):
                working = work / str(index)
                self.files.mkdir(working)
                items.append(
                    ConversionInput(
                        source,
                        working / f"{Path(name).stem}.{target}",
                        self.repository.jobs[identifier].inputs[index],
                    )
                )

            def on_progress(value):
                if value.get("warning"):
                    warnings.append(
                        warning_record(
                            value["warning"], index=value.get("index"), message_info=value.get("warning_info")
                        )
                    )
                    return
                index = max(0, min(len(sources) - 1, value.get("index", 0)))
                fraction = value.get("fraction")
                completed = max(0, min(1, fraction)) if fraction is not None else 0
                changes = dict(
                    message=f"Файл {index + 1}/{len(sources)} · {value['detail']}",
                    message_info={
                        "code": "job_file_progress",
                        "parameters": {
                            "current": index + 1,
                            "total": len(sources),
                            "detail": value["detail"],
                            "detail_info": value.get("message_info"),
                        },
                    },
                    phase="converting",
                    progress_indeterminate=fraction is None,
                    progress=5 + int(value.get("overall", (index + completed) / len(sources)) * 80),
                )
                tracker.record(value, **changes)

            converted = self.engine.convert_many(items, target, options, on_progress)
            failures = [InputFailure.model_validate(item) for item in getattr(converted, "failures", [])]
            if not converted and failures:
                self.repository.update(identifier, failures=failures)
                first = failures[0]
                raise WorkerError(first.model_dump(exclude={"index"}))
            if local:
                self.local_inputs.resources.validate_originals(self.repository._local_records(identifier))
            for warning_source_index, source in enumerate(sources):
                engine = engine_for(source.suffix[1:], target) if options.operation == "convert" else None
                if engine in ("markup", "ebooks"):
                    add_warning(
                        "Структура и текст преобразованы. Сложные стили, интерактивные элементы "
                        "и внешние ресурсы могут не сохраниться. Книги с DRM не поддерживаются.",
                        code="warning_document_layout",
                        index=warning_source_index,
                    )
                if source.suffix[1:] == "svg":
                    add_warning(
                        "SVG растеризуется. Обратная векторизация изображений не выполняется.",
                        code="warning_svg_raster",
                        index=warning_source_index,
                    )
                if engine in ("document", "spreadsheet", "presentation"):
                    add_warning(
                        "Office: сложная вёрстка и отсутствующие шрифты могут изменить внешний вид.",
                        code="warning_office_layout",
                        index=warning_source_index,
                    )
                if source.suffix == ".pdf" and target == "docx":
                    add_warning(
                        "PDF → DOCX: восстановлены текст, таблицы и изображения. "
                        "Сложная вёрстка и шрифты могут отличаться. "
                        "На сканах OCR восстанавливает редактируемый текст.",
                        code="warning_pdf_word",
                        index=warning_source_index,
                    )
                if engine == "ocr" or (
                    source.suffix == ".pdf" and target in ("txt", "docx") and options.ocr_mode != "off"
                ):
                    add_warning(
                        "OCR: проверьте имена, числа и мелкий текст; возможны ошибки распознавания.",
                        code="warning_ocr_review",
                        index=warning_source_index,
                    )
                if engine == "data" and source.suffix[1:].lower() in SQLITE:
                    add_warning(
                        "Экспортированы данные таблиц SQLite без индексов, связей и триггеров. "
                        "BLOB сохранён текстом base64:…; Base64 не распознаётся автоматически при импорте. "
                        "Различие NULL и пустой строки полностью сохраняется в JSON.",
                        code="warning_sqlite_tables",
                        index=warning_source_index,
                    )
                if source.suffix == ".xlsx" and target in ("csv", "tsv", "json", "sqlite"):
                    add_warning(
                        "Экспортированы выбранные листы. Формулы заменяются сохранёнными значениями; "
                        "для пересчёта сначала откройте и сохраните книгу в Excel или LibreOffice.",
                        code="warning_sheet_values",
                        index=warning_source_index,
                    )
                if source.suffix[1:] in ("gif", "webp", "tif", "tiff", "avif", "heic", "heif"):
                    if target not in ("gif", "webp", "tiff", "pdf"):
                        add_warning(
                            "Для статического формата сохраняется только первый кадр или страница.",
                            code="warning_first_frame",
                            index=warning_source_index,
                        )
            if options.merge:
                self.cancellation.check_cancelled()
                self.repository.update(
                    identifier,
                    message="Объединяем PDF",
                    message_info={"code": "job_merging", "parameters": {}},
                    phase="merging",
                    progress=88,
                    progress_indeterminate=True,
                )
                merged = work / "Объединённый документ.pdf"
                self.merger.merge(converted, merged)
                converted = [merged]
            for index, path in enumerate(converted):
                self.cancellation.check_cancelled()
                if not self.files.is_file(path) or not self.files.size(path):
                    raise ConversionError("Движок создал пустой файл.", code="engine_empty_file")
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
                    size=self.files.size(path),
                    source_index=source_index,
                    source_id=self.repository.jobs[identifier].inputs[source_index].id
                    if source_index is not None
                    else None,
                    source_page=source_page,
                )
                self.files.move(path, self.repository.file_path(identifier, item))
                outputs.append(item)
            if options.operation == "compress" and options.compression_total_bytes:
                actual = sum(item.size for item in outputs)
                if actual > options.compression_total_bytes:
                    add_warning(
                        f"Суммарный лимит не достигнут: {actual} байт "
                        f"при лимите {options.compression_total_bytes} байт.",
                        code="warning_total_unmet",
                        parameters={"actual": actual, "limit": options.compression_total_bytes},
                    )

            warning_messages, warning_details = pack_warnings(warnings)
            final_state = dict(
                status="partial" if failures else "done",
                progress=100,
                message=f"Готово: {len(sources) - len(failures)} из {len(sources)}; ошибки: {len(failures)}"
                if failures
                else "Готово к скачиванию",
                message_info={
                    "code": "job_partial" if failures else "job_done",
                    "parameters": {
                        "completed": len(sources) - len(failures),
                        "total": len(sources),
                        "failed": len(failures),
                    },
                },
                failures=failures,
                outputs=outputs,
                warnings=warning_messages,
                warning_details=warning_details,
                phase="done",
                output_size=sum(item.size for item in outputs),
                progress_indeterminate=False,
            )
        except Cancelled:
            raise
        except Exception as exc:
            logger.exception("Conversion failed for job %s", identifier)
            failure = exc.failure if isinstance(exc, WorkerError) else describe(exc)
            final_state = dict(
                status="failed",
                phase="failed",
                message="Не удалось конвертировать",
                message_info={"code": "job_failed", "parameters": {}},
                error=failure["message"],
                error_action=failure["action"],
                error_code=failure["code"],
                error_info=failure.get("message_info"),
                error_action_info=failure.get("action_info"),
                progress_indeterminate=False,
            )
            self.files.remove_tree(destination, ignore_errors=True)
        finally:
            self.files.remove_tree(work, ignore_errors=True)
        if final_state["status"] in ("done", "partial") and self.on_completed:
            try:
                # Пока копируются постоянные результаты, задание остаётся running.
                # Поэтому закрытие приложения дожидается и автосохранения.
                self.cancellation.check_cancelled()
                self.repository.update(
                    identifier,
                    phase="saving",
                    message="Сохраняем результаты в папку",
                    progress=98,
                    message_info={"code": "job_saving", "parameters": {}},
                )
                self.on_completed(self.repository.get(identifier).model_copy(update=final_state))
            except Cancelled:
                raise
            except Exception:
                logger.exception("Result completion handler failed for %s", identifier)
        self.cancellation.check_cancelled()
        if final_state["status"] in ("done", "partial"):
            visual = target in (*IMAGES, "pdf") and any(
                Path(name).suffix.lower()[1:] in (*IMAGES, "pdf") for name in names
            )
            if (visual or final_state["status"] == "partial") and not local:
                self.repository.update(identifier, input_retained=True)
                final_state["input_retained"] = self.repository._retain_retry(identifier)
                if final_state["status"] == "partial":
                    final_state["retry_available"] = final_state["input_retained"]
            else:
                self.files.remove_tree(folder / "input", ignore_errors=True)
                if final_state["status"] == "partial":
                    final_state["retry_available"] = self.repository._retain_retry(identifier)
        else:
            final_state["retry_available"] = self.repository._retain_retry(identifier)
        final_state["finished_at"] = self.clock.time()
        snapshot = self.repository.get(identifier).model_copy(update=final_state)
        final_state["input_progress"] = finish_inputs(snapshot, now=self.clock.time())
        self.repository.update(identifier, **final_state)

    def _finish_cancel(self, identifier):
        folder = self.repository.root / identifier
        self.files.remove_tree(folder / "work", ignore_errors=True)
        self.files.remove_tree(folder / "output", ignore_errors=True)
        self.files.unlink(folder / "results.zip", missing_ok=True)
        self.repository.update(
            identifier,
            status="cancelled",
            phase="cancelled",
            message="Отменено",
            message_info={"code": "job_cancelled", "parameters": {}},
            outputs=[],
            output_size=0,
            error=None,
            error_action=None,
            error_info=None,
            error_action_info=None,
            progress_indeterminate=False,
            finished_at=self.clock.time(),
            retry_available=self.repository._retain_retry(identifier),
            input_progress=finish_inputs(self.repository.get(identifier), "cancelled", now=self.clock.time()),
        )
