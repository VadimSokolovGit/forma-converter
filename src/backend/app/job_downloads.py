"""Owns download pins and archive locks; storage is provided explicitly."""

import threading
import zipfile
from pathlib import Path

from app.errors import ConversionError

COMPRESSED_OUTPUTS = {
    "jpg",
    "jpeg",
    "png",
    "webp",
    "avif",
    "heic",
    "heif",
    "gif",
    "pdf",
    "docx",
    "xlsx",
    "pptx",
    "odt",
    "ods",
    "odp",
    "epub",
    "zip",
    "7z",
    "gz",
    "tgz",
    "bz2",
    "xz",
    "mp3",
    "mp4",
    "m4v",
    "mov",
    "mkv",
    "webm",
    "ogg",
    "opus",
    "flac",
    "aac",
    "m4a",
    "wma",
    "wmv",
}


class JobDownloads:
    def __init__(self, repository):
        self.repository = repository
        self.pins = {}
        self.archive_locks = {}

    def is_pinned(self, identifier):
        with self.repository.lock:
            return bool(self.pins.get(identifier))

    def forget(self, identifier):
        self.archive_locks.pop(identifier, None)

    def acquire_download(self, identifier):
        """Pin one job without holding the queue lock during IO."""
        with self.repository.lock:
            job = self.repository.jobs.get(identifier)
            if job is None or job.status not in ("done", "partial"):
                raise ConversionError("Результат ещё не готов или уже удалён.", code="download_unavailable")
            self.pins[identifier] = self.pins.get(identifier, 0) + 1
            return job.model_copy(deep=True)

    def release_download(self, identifier):
        with self.repository.lock:
            count = self.pins.get(identifier, 0)
            if count <= 1:
                self.pins.pop(identifier, None)
            else:
                self.pins[identifier] = count - 1

    def archive(self, identifier):
        """ZIP по запросу. Результат защищён от очистки до release_download."""
        with self.repository.lock:
            job = self.repository.jobs.get(identifier)
            if job is None or job.status not in ("done", "partial"):
                raise ConversionError("Результат ещё не готов или уже удалён.", code="download_unavailable")
            outputs = list(job.outputs)
            self.pins[identifier] = self.pins.get(identifier, 0) + 1
            archive_lock = self.archive_locks.setdefault(identifier, threading.Lock())
        folder = self.repository.root / identifier
        destination = folder / "results.zip"
        temporary = folder / "results.zip.tmp"
        try:
            # Не держим общую блокировку очереди при дисковой работе.
            with archive_lock:
                if not destination.is_file():
                    try:
                        with zipfile.ZipFile(temporary, "w", allowZip64=True) as archive:
                            used = set()
                            for index, item in enumerate(outputs):
                                name, number = item.name, index + 1
                                while name.casefold() in used:
                                    name = f"{number} — {item.name}"
                                    number += 1
                                used.add(name.casefold())
                                compression = (
                                    zipfile.ZIP_STORED
                                    if Path(item.name).suffix[1:].lower() in COMPRESSED_OUTPUTS
                                    else zipfile.ZIP_DEFLATED
                                )
                                archive.write(
                                    self.repository.file_path(identifier, item),
                                    name,
                                    compress_type=compression,
                                    compresslevel=1,
                                )
                        temporary.replace(destination)
                    finally:
                        temporary.unlink(missing_ok=True)
            return destination
        except BaseException:
            self.release_download(identifier)
            raise
