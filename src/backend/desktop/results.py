"""Постоянные копии результатов и настройки. Не зависят от окна и HTTP API."""

import json
import logging
import os
import re
import threading
from pathlib import Path

from domain.errors import ConversionError
from domain.models import Job
from infrastructure.processes.execution import check_cancelled

logger = logging.getLogger(__name__)


class ResultError(ConversionError, ValueError):
    pass


def downloads_folder() -> Path:
    if os.name == "nt":
        # Учитываем перемещённую папку загрузок Windows, включая OneDrive.
        import winreg

        try:
            key_name = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_name) as key:
                value, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
                return Path(os.path.expandvars(value))
        except OSError:
            pass
    return Path.home() / "Downloads"


class ResultService:
    def __init__(self, store, storage: Path, default_folder: Path | None = None):
        self._store = store
        self._path = storage / "desktop-results.json"
        self._lock = threading.RLock()
        self._folder = default_folder or downloads_folder() / "Forma"
        self._auto_save = True
        self._jobs = {}
        try:
            saved = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(saved.get("folder"), str) and Path(saved["folder"]).is_absolute():
                self._folder = Path(saved["folder"])
            self._auto_save = saved.get("auto_save", True) is True
            self._jobs = saved.get("jobs", {}) if isinstance(saved.get("jobs"), dict) else {}
        except (OSError, ValueError, TypeError):
            pass

    def _persist(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                {
                    "folder": str(self._folder),
                    "auto_save": self._auto_save,
                    "jobs": self._jobs,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        temporary.replace(self._path)

    def settings(self) -> dict:
        with self._lock:
            return {"folder": str(self._folder), "auto_save": self._auto_save}

    def choose_folder(self, folder: Path) -> dict:
        folder = folder.resolve(strict=True)
        if not folder.is_dir() or folder.is_relative_to(self._store.root.resolve()):
            raise ResultError(
                "Выберите обычную папку вне временного хранилища заданий Forma.", code="result_folder_invalid"
            )
        with self._lock:
            self._folder = folder
            self._persist()
            return self.settings()

    def set_auto_save(self, enabled: bool) -> dict:
        if not isinstance(enabled, bool):
            raise ResultError("Недопустимое значение автосохранения.", code="result_autosave_invalid")
        with self._lock:
            self._auto_save = enabled
            self._persist()
            return self.settings()

    def _job(self, identifier: str) -> Job:
        if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
            raise ResultError("Некорректное задание.", code="result_job_invalid")
        job = self._store.get(identifier)
        if job is None or job.status not in ("done", "partial"):
            raise ResultError(
                "Результат недоступен. Возможно, срок временного хранения уже истёк.", code="result_expired"
            )
        return job

    @staticmethod
    def _copy(source: Path, folder: Path, name: str) -> Path:
        name = re.split(r"[/\\]", name)[-1]
        name = re.sub(r'[\x00-\x1f<>:"|?*]', "_", name).strip(" .")
        stem, suffix = Path(name).stem[:100], Path(name).suffix
        if not stem or stem.split(".")[0].upper() in {
            "CON",
            "PRN",
            "AUX",
            "NUL",
            *[f"COM{i}" for i in range(1, 10)],
            *[f"LPT{i}" for i in range(1, 10)],
        }:
            stem = "_" + stem
        folder.mkdir(parents=True, exist_ok=True)
        for index in range(1, 10001):
            destination = folder / f"{stem}{f' ({index})' if index > 1 else ''}{suffix}"
            try:
                stream = destination.open("xb")
            except FileExistsError:
                continue
            try:
                with stream, source.open("rb") as original:
                    while chunk := original.read(1024 * 1024):
                        check_cancelled()
                        stream.write(chunk)
            except BaseException:
                destination.unlink(missing_ok=True)
                raise
            return destination
        raise ResultError(
            "Слишком много файлов с одинаковым именем. Выберите другую папку.", code="result_name_conflict"
        )

    def _save(self, job: Job, file_id: str | None = None) -> dict:
        with self._lock:
            record = self._jobs.setdefault(job.id, {"files": {}, "error": None})
            try:
                outputs = [item for item in job.outputs if file_id is None or item.id == file_id]
                if not outputs:
                    raise ResultError("Файл не найден в результатах задания.", code="result_file_missing")
                for item in outputs:
                    existing = record["files"].get(item.id)
                    if existing and Path(existing).is_file():
                        continue
                    source = self._store.file_path(job.id, item)
                    destination = self._copy(source, self._folder, item.name)
                    record["files"][item.id] = str(destination)
                    # Сохраняем после каждого файла: частичный успех переживёт сбой диска.
                    self._persist()
                record["error"] = None
                record["error_info"] = None
            except OSError as exc:
                logger.exception("Cannot save desktop result")
                record["error"] = (
                    "Не удалось сохранить файл. Проверьте папку, свободное место и права доступа."
                )
                record["error_info"] = {"code": "result_save_failed", "parameters": {}}
                raise ResultError(record["error"], code="result_save_failed") from exc
            finally:
                self._persist()
            return self.saved_jobs([job.id])[job.id]

    def on_completed(self, job: Job):
        with self._lock:
            if not self._auto_save:
                return
        self._store.update(
            job.id,
            message="Сохраняем результаты в папку",
            progress=98,
            message_info={"code": "job_saving", "parameters": {}},
        )
        try:
            self._save(job)
        except (OSError, ResultError):
            logger.warning("Conversion succeeded, automatic saving failed for %s", job.id)

    def save_job(self, identifier: str, file_id: str | None = None) -> dict:
        # Очистка временных файлов не может оборвать ручное копирование.
        job = self._job(identifier)
        try:
            self._store.acquire_download(identifier)
        except ConversionError as exc:
            raise ResultError(str(exc), code=exc.code, parameters=exc.parameters) from exc
        try:
            return self._save(job, file_id)
        finally:
            self._store.release_download(identifier)

    def saved_jobs(self, identifiers: list[str]) -> dict:
        if not isinstance(identifiers, list) or len(identifiers) > 30:
            raise ResultError("Некорректный список заданий.", code="result_jobs_invalid")
        with self._lock:
            result = {}
            for identifier in identifiers:
                if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
                    raise ResultError("Некорректное задание.", code="result_job_invalid")
                record = self._jobs.get(identifier, {})
                result[identifier] = {
                    "files": {
                        key: value for key, value in record.get("files", {}).items() if Path(value).is_file()
                    },
                    "error": record.get("error"),
                }
                if record.get("error_info") is not None:
                    result[identifier]["error_info"] = record["error_info"]
            return result

    def saved_file(self, identifier: str, file_id: str) -> Path:
        if not isinstance(file_id, str) or not re.fullmatch(r"\d{4}", file_id):
            raise ResultError("Некорректный файл.", code="result_file_invalid")
        existing = self.saved_jobs([identifier])[identifier]["files"].get(file_id)
        if existing:
            # Постоянная копия доступна и после удаления временного задания.
            return Path(existing)
        self.save_job(identifier, file_id)
        return Path(self.saved_jobs([identifier])[identifier]["files"][file_id])
