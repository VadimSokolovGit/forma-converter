"""Native file grants. JavaScript receives opaque IDs, never arbitrary path access."""

import threading
import uuid
from pathlib import Path

from app import preview
from app.config import MAX_FILE_BYTES
from app.converters.data import sheet_names
from app.dependencies import capabilities
from app.errors import ConversionError
from app.formats import engine_for
from app.inspection import SUPPORTED_INPUTS, source_extension
from app.local_files import MIB, file_limit, fingerprint, validate_originals
from app.models import Options


class InputService:
    def __init__(self, store):
        self.store = store
        self.lock = threading.RLock()
        self.files = {}

    def register(self, paths, allow_unknown=False):
        files, errors = [], []
        for value in paths[:20]:
            try:
                path = Path(value).resolve(strict=True)
                extension = source_extension(path)
                if extension not in SUPPORTED_INPUTS and not allow_unknown:
                    raise ConversionError("Добавьте поддерживаемое расширение к имени файла.")
                record = fingerprint(path)
                record["name"] = (
                    (path.stem if path.suffix[1:].lower() in SUPPORTED_INPUTS else path.name)[:100]
                    + "."
                    + extension
                )
                if allow_unknown:
                    from app.main import safe_name

                    record["name"] = safe_name(path.name)
                limit = file_limit(extension)
                if not record["size"] or record["size"] > limit:
                    raise ConversionError(f"Для этого типа допустим непустой файл до {limit // MIB} МБ.")
                identifier = uuid.uuid4().hex
                with self.lock:
                    if len(self.files) >= 200:
                        raise ConversionError("Очистите список файлов перед добавлением новых.")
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
                errors.append(f"«{Path(value).name}»: {exc}")
        return {"files": files, "errors": errors}

    def _record(self, identifier):
        with self.lock:
            record = self.files.get(identifier)
        if record is None:
            raise ConversionError("Файл больше не выбран. Добавьте его заново.")
        validate_originals([record])
        return record

    def release(self, identifiers):
        with self.lock:
            for identifier in identifiers[:200]:
                self.files.pop(identifier, None)
        return True

    def preview(self, identifier, page=None, zoom=1):
        path = Path(self._record(identifier)["path"])
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ConversionError("Предпросмотр доступен до 100 МБ. Файл можно конвертировать без миниатюры.")
        return preview.from_path(path, page, zoom)

    def sheets(self, identifier):
        path = Path(self._record(identifier)["path"])
        if source_extension(path) != "xlsx":
            raise ConversionError("Выбор листов доступен для XLSX.")
        try:
            with path.open("rb") as stream:
                return {"sheets": sheet_names(stream)}
        except Exception as exc:
            raise ConversionError(
                "Не удалось прочитать листы XLSX. Проверьте файл и отсутствие пароля."
            ) from exc

    def convert(self, identifiers, target, settings):
        if not isinstance(identifiers, list) or not 1 <= len(identifiers) <= 20:
            raise ConversionError("Выберите от 1 до 20 файлов.")
        records = [self._record(identifier) for identifier in identifiers]
        names = [item["name"] for item in records]
        options = Options.model_validate(settings)
        if options.merge and target != "pdf":
            raise ConversionError("Объединение доступно только для PDF.")
        engines = capabilities()
        for name in names:
            engine = engine_for(Path(name).suffix[1:], target)
            if options.operation != "convert":
                from app.converters.compression import validate

                validate(Path(name).suffix[1:], target, options)
                continue
            if not engine:
                raise ConversionError("Выбранное преобразование не поддерживается.")
            if not engines[engine]["available"]:
                raise ConversionError(engines[engine].get("hint", "Установите необходимый движок."))
        return self.store.submit_local(records, names, target, options).model_dump(mode="json")
