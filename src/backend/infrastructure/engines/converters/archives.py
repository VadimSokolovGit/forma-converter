"""Перепаковка архивов без извлечения путей, ссылок и устройств из исходника."""

import bz2
import gzip
import lzma
import re
import stat
import tarfile
import threading
import zipfile
from pathlib import Path, PurePosixPath

import py7zr
from domain.errors import ConversionError
from py7zr.io import Py7zIO, WriterFactory

from infrastructure.processes.execution import report

MAX_EXPANDED = 500 * 1024 * 1024
MAX_ENTRIES = 2000


def safe_member(name: str) -> str:
    name = name.replace("\\", "/").rstrip("/")
    parts = PurePosixPath(name).parts
    if (
        not parts
        or name.startswith("/")
        or any(
            part in (".", "..")
            or re.search(r'[\x00-\x1f<>:"|?*]', part)
            or part.endswith((" ", "."))
            or re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?", part)
            for part in parts
        )
    ):
        raise ConversionError(
            "В архиве небезопасный путь. Удалите пути с «..», ссылки и системные имена.",
            code="archive_unsafe_path",
        )
    return "/".join(parts)


class Budget:
    def __init__(self, root):
        self.root, self.total, self.names = root, 0, set()
        self.lock = threading.Lock()

    def path(self, name):
        name = safe_member(name)
        if name.casefold() in self.names or len(self.names) >= MAX_ENTRIES:
            raise ConversionError(
                "В архиве повторяющиеся имена или слишком много файлов: максимум 2000.",
                code="archive_names_limit",
            )
        self.names.add(name.casefold())
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def account(self, count):
        with self.lock:
            self.total += count
            if self.total > MAX_EXPANDED:
                raise ConversionError(
                    "Архив слишком большой после распаковки: максимум 500 МБ.", code="archive_extract_limit"
                )

    def copy(self, source, destination):
        with destination.open("xb") as stream:
            while data := source.read(1024 * 1024):
                self.account(len(data))
                stream.write(data)


class Sink(Py7zIO):
    def __init__(self, path, budget):
        self.file, self.budget, self.length = path.open("xb+"), budget, 0

    def write(self, data):
        self.budget.account(len(data))
        written = self.file.write(data)
        self.length = max(self.length, self.file.tell())
        return written

    def read(self, size=None):
        return self.file.read(-1 if size is None else size)

    def seek(self, offset, whence=0):
        return self.file.seek(offset, whence)

    def flush(self):
        if not self.file.closed:
            self.file.flush()

    def size(self):
        return self.length

    def close(self):
        self.file.close()


class Factory(WriterFactory):
    def __init__(self, budget):
        self.budget, self.sinks = budget, []

    def create(self, filename):
        sink = Sink(self.budget.path(filename), self.budget)
        self.sinks.append(sink)
        return sink


def unpack(source: Path, root: Path, single_name="content.bin", selected=None):
    budget = Budget(root)
    suffix = source.suffix.lower()[1:]
    chosen = None
    if selected is not None:
        from infrastructure.engines.archive_contents import inspect, selected_files

        chosen = selected_files(inspect(source, suffix, single_name)["entries"], selected)

    report(None, "Читаем содержимое архива", code="progress_archive_read")
    if suffix == "zip":
        with zipfile.ZipFile(source) as archive:
            if len(archive.infolist()) > MAX_ENTRIES:
                raise ConversionError(
                    "В архиве слишком много файлов: максимум 2000.", code="archive_files_limit"
                )
            for item in archive.infolist():
                if chosen is not None and safe_member(item.filename) not in chosen:
                    continue
                path = budget.path(item.filename)
                if stat.S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1:
                    raise ConversionError(
                        "Архив содержит ссылки или защиту паролем. Снимите защиту и ссылки.",
                        code="archive_remove_links_password",
                    )
                if item.is_dir():
                    path.mkdir(exist_ok=True)
                else:
                    if item.file_size > MAX_EXPANDED:
                        raise ConversionError(
                            "Файл в архиве слишком большой: максимум 500 МБ.", code="archive_member_limit"
                        )
                    with archive.open(item) as stream:
                        budget.copy(stream, path)
    elif suffix == "7z":
        with py7zr.SevenZipFile(source) as archive:
            if archive.needs_password():
                raise ConversionError(
                    "Архив защищён паролем. Снимите защиту.", code="archive_remove_password"
                )
            items = archive.list()
            if len(items) > MAX_ENTRIES or sum(i.uncompressed for i in items) > MAX_EXPANDED:
                raise ConversionError(
                    "Архив слишком большой: максимум 2000 файлов и 500 МБ.", code="archive_combined_limit"
                )
            for item in items:
                safe_member(item.filename)
                if item.is_symlink or not (item.is_file or item.is_directory):
                    raise ConversionError(
                        "Архив содержит ссылки. Удалите ссылки и повторите.", code="archive_remove_links"
                    )
            factory = Factory(budget)
            try:
                if chosen is None:
                    archive.extractall(factory=factory)
                else:
                    archive.extract(
                        targets=[item.filename for item in items if safe_member(item.filename) in chosen],
                        factory=factory,
                    )
            finally:
                for sink in factory.sinks:
                    sink.close()
            for item in items:
                if item.is_directory and chosen is None:
                    (root / safe_member(item.filename)).mkdir(parents=True, exist_ok=True)
    else:
        try:
            archive = tarfile.open(source, "r:*")
        except tarfile.ReadError:
            opener = {"gz": gzip.open, "bz2": bz2.open, "xz": lzma.open}.get(suffix)
            if not opener:
                raise ConversionError("Не удалось прочитать TAR-архив.", code="archive_tar_failed") from None
            with opener(source, "rb") as stream:
                budget.copy(stream, budget.path(single_name))
        else:
            with archive:
                for item in archive:
                    if chosen is not None and safe_member(item.name) not in chosen:
                        continue
                    path = budget.path(item.name)
                    if item.isdir():
                        path.mkdir(exist_ok=True)
                    elif item.isfile():
                        if item.size > MAX_EXPANDED:
                            raise ConversionError(
                                "Файл в архиве слишком большой: максимум 500 МБ.", code="archive_member_limit"
                            )
                        with archive.extractfile(item) as stream:
                            budget.copy(stream, path)
                    else:
                        raise ConversionError(
                            "В архиве есть ссылки или устройства. Допустимы обычные файлы и папки.",
                            code="archive_regular_entries",
                        )
    return budget


def convert(source, output, target, options):
    root = output.parent / "unpacked"
    root.mkdir()
    unpack(source, root, output.stem)
    paths = sorted(root.rglob("*"))
    if not paths:
        raise ConversionError("Архив пуст. Добавьте файлы и повторите.", code="archive_empty")
    report(
        None,
        "Упаковываем файлы · " + target.upper(),
        code="progress_archive_pack",
        parameters={"format": target.upper()},
    )
    if target == "zip":
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in paths:
                archive.write(path, path.relative_to(root))
    elif target == "7z":
        with py7zr.SevenZipFile(output, "w") as archive:
            for path in paths:
                archive.write(path, str(path.relative_to(root)))
    else:
        compression = {"tar": "", "gz": "gz", "tgz": "gz", "bz2": "bz2", "xz": "xz"}[target]
        if target in ("gz", "bz2", "xz"):
            output = output.with_name(output.stem.removesuffix(".tar") + ".tar." + target)
        with tarfile.open(output, "w:" + compression) as archive:
            for path in paths:
                archive.add(path, arcname=str(path.relative_to(root)), recursive=False)
    return [output]
