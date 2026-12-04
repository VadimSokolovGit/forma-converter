"""Native file grants. JavaScript receives opaque IDs, never arbitrary path access."""

import threading
import uuid
from contextlib import ExitStack, contextmanager
from functools import wraps
from pathlib import Path

from domain.errors import ConversionError
from infrastructure.config import MAX_FILE_BYTES

from app.filenames import safe_name
from app.job_preparation import prepare_job
from app.local_files import MIB, file_limit, fingerprint, validate_originals


def leased_input(function):
    @wraps(function)
    def call(self, identifier, *args, **kwargs):
        with self._using(identifier):
            return function(self, identifier, *args, **kwargs)

    return call


class InputService:
    def __init__(self, store, *, features=None):
        from bootstrap import build_features

        self.features = features if features is not None else getattr(store, "features", None)
        if self.features is None:
            self.features = build_features()
        self.store = store
        self.lock = threading.RLock()
        self.files = {}

    def register(self, paths, allow_unknown=False):
        files, errors, error_details = [], [], []
        for value in paths[:20]:
            try:
                path = Path(value).resolve(strict=True)
                raw_extension = path.suffix[1:].lower()
                database_archive = allow_unknown and raw_extension in ("sqlite", "sqlite3", "db")
                extension = (raw_extension if database_archive else
                             self.features.inspection.source_extension(path))
                if extension in ("sqlite", "sqlite3", "db") and not allow_unknown:
                    with path.open("rb") as stream:
                        detected = self.features.inspection.detect_extension(stream)
                    if not detected or detected[0] != "sqlite":
                        raise ConversionError("Файл не является базой SQLite.", code="sqlite_invalid")
                if extension not in self.features.inspection.supported_inputs and not allow_unknown:
                    raise ConversionError(
                        "Добавьте поддерживаемое расширение к имени файла.", code="native_extension_required"
                    )
                record = fingerprint(path)
                record["name"] = (
                    (path.stem
                     if path.suffix[1:].lower() in self.features.inspection.supported_inputs
                     else path.name)[:100]
                    + "."
                    + extension
                )
                if allow_unknown:
                    record["name"] = safe_name(path.name)
                limit = file_limit("" if database_archive else extension)
                if not record["size"] or record["size"] > limit:
                    raise ConversionError(
                        f"Для этого типа допустим непустой файл до {limit // MIB} МБ.",
                        code="native_file_limit",
                        parameters={"maximum": limit // MIB},
                    )
                identifier = uuid.uuid4().hex
                with self.lock:
                    if len(self.files) >= 200:
                        raise ConversionError(
                            "Очистите список файлов перед добавлением новых.", code="native_file_list_full"
                        )
                    if self.store is not None:
                        self.store.temporary.pin(path)
                    self.files[identifier] = record
                files.append(
                    {
                        "nativeId": identifier,
                        "name": record["name"],
                        "size": record["size"],
                        "lastModified": record["mtime"] // 1_000_000,
                    }
                )
            except (OSError, ConversionError) as exc:
                name = Path(value).name
                errors.append(f"«{name}»: {exc}")
                info = getattr(exc, "error_info", None)
                if info is None and isinstance(exc, OSError):
                    code = (
                        "native_file_missing"
                        if isinstance(exc, FileNotFoundError)
                        else "failure_access_denied"
                        if isinstance(exc, PermissionError)
                        else "native_check_parameters"
                    )
                    info = {"code": code, "parameters": {}}
                error_details.append(
                    {
                        "error_index": len(errors) - 1,
                        "message": errors[-1],
                        "name": name,
                        "message_info": {
                            "code": "native_file_rejected",
                            "parameters": {
                                "name": name,
                                "detail": str(exc),
                                "detail_info": info,
                            },
                        },
                    }
                )
        return {"files": files, "errors": errors, "error_details": error_details}

    def _record(self, identifier):
        with self.lock:
            record = self.files.get(identifier)
        if record is None:
            raise ConversionError(
                "Файл больше не выбран. Добавьте его заново.", code="native_file_unselected"
            )
        validate_originals([record])
        return record

    @contextmanager
    def _using(self, identifier):
        with ExitStack() as stack:
            with self.lock:
                record = self.files.get(identifier)
                if record is None:
                    raise ConversionError(
                        "Файл больше не выбран. Добавьте его заново.", code="native_file_unselected"
                    )
                stack.enter_context(self.store.temporary.hold(record["path"]))
            validate_originals([record])
            yield record

    def release(self, identifiers):
        with self.lock:
            released = [self.files.pop(identifier, None) for identifier in identifiers[:200]]
        for record in released:
            if record and self.store is not None:
                self.store.temporary.unpin(record["path"])
        return True

    @leased_input
    def preview(self, identifier, page=None, zoom=1):
        path = Path(self._record(identifier)["path"])
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ConversionError(
                "Предпросмотр доступен до 100 МБ. Файл можно конвертировать без миниатюры.",
                code="native_preview_limit",
            )
        return self.features.previews.from_path(path, page, zoom)

    @leased_input
    def sheets(self, identifier):
        path = Path(self._record(identifier)["path"])
        if self.features.inspection.source_extension(path) != "xlsx":
            raise ConversionError("Выбор листов доступен для XLSX.", code="sheet_xlsx_only")
        try:
            with path.open("rb") as stream:
                return {"sheets": self.features.inspection.sheet_names(stream)}
        except Exception as exc:
            raise ConversionError(
                "Не удалось прочитать листы XLSX. Проверьте файл и отсутствие пароля.",
                code="sheet_read_failed",
            ) from exc

    @leased_input
    def database_tables(self, identifier, table=None):
        path = Path(self._record(identifier)["path"])
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ConversionError("Предпросмотр доступен до 100 МБ. Файл можно конвертировать без миниатюры.",
                                  code="native_preview_limit")
        if self.features.inspection.source_extension(path) not in ("sqlite", "sqlite3", "db"):
            raise ConversionError("Файл не является базой SQLite.", code="sqlite_invalid")
        return self.features.inspection.database_tables(path, table)

    @leased_input
    def archive_contents(self, identifier):
        record = self._record(identifier)
        path = Path(record["path"])
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ConversionError("Просмотр архива доступен до 100 МБ.", code="native_archive_limit")
        return self.features.archives.inspect(path, path.suffix[1:].lower(), Path(record["name"]).stem)

    @leased_input
    def editor_source(self, identifier):
        path = Path(self._record(identifier)["path"])
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ConversionError("Редактор принимает изображения до 100 МБ.", code="image_editor_bytes")
        extension = self.features.inspection.source_extension(path)
        return self.features.editors.source(path.read_bytes(), extension)

    @leased_input
    def editor_save(self, identifier, image):
        import base64
        import binascii

        original = self._record(identifier)
        if (
            not isinstance(image, str)
            or not image.startswith("data:image/png;base64,")
            or len(image) > MAX_FILE_BYTES * 4 // 3 + 100
        ):
            raise ConversionError("Некорректный результат редактора.", code="native_editor_result_invalid")
        try:
            content = base64.b64decode(image.split(",", 1)[1], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ConversionError(
                "Некорректный результат редактора.", code="native_editor_result_invalid"
            ) from exc
        # Validate dimensions and image contents before persisting.
        self.features.editors.source(content, "png")
        path = self.store.temporary.create(content)
        try:
            result = self.register([str(path)])
            if not result["files"]:
                raise ConversionError(
                    "Не удалось сохранить результат редактора.", code="native_editor_save_failed"
                )
            record = result["files"][0]
            name = Path(original["name"]).stem + "-edited.png"
            with self.lock:
                self.files[record["nativeId"]]["name"] = name
            record["name"] = name
            return record
        finally:
            self.store.temporary.finish_creation(path)

    def convert(self, identifiers, target, settings):
        if not isinstance(identifiers, list) or not 1 <= len(identifiers) <= 20:
            raise ConversionError("Выберите от 1 до 20 файлов.", code="native_file_count")
        with ExitStack() as stack:
            records = [stack.enter_context(self._using(identifier)) for identifier in identifiers]
            names = [item["name"] for item in records]
            options = prepare_job(names, target, settings)
            return self.store.submit_local(records, names, target, options).model_dump(mode="json")
