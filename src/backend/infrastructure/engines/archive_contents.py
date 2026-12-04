"""Read archive directories without extracting files or trusting member paths."""

import bz2
import gzip
import lzma
import stat
import tarfile
import zipfile

import py7zr
from domain.errors import ConversionError

from infrastructure.engines.converters.archives import MAX_ENTRIES, MAX_EXPANDED, safe_member
from infrastructure.processes.execution import check_cancelled


def inspect(source, extension, single_name):
    entries, names, expanded = [], set(), 0

    def add(name, directory, size):
        nonlocal expanded
        check_cancelled()
        if size < 0:
            raise ConversionError("Некорректный размер элемента архива.", code="archive_entry_size_invalid")
        name = safe_member(name)
        if len(name) > 1024 or len(name.split("/")) > 20:
            raise ConversionError("Слишком длинный или глубокий путь в архиве.", code="archive_path_limit")
        if name.casefold() in names or len(entries) >= MAX_ENTRIES:
            raise ConversionError(
                "Повторяющиеся имена или более 2000 элементов в архиве.", code="archive_entries_invalid"
            )
        names.add(name.casefold())
        expanded += size
        if expanded > MAX_EXPANDED:
            raise ConversionError("После распаковки архив превышает 500 МБ.", code="archive_expanded_limit")
        entries.append({"path": name, "directory": directory, "size": size})

    try:
        if extension == "zip":
            with zipfile.ZipFile(source) as archive:
                for item in archive.infolist():
                    if stat.S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1:
                        raise ConversionError(
                            "Архив содержит ссылки или защищён паролем.", code="archive_links_password"
                        )
                    add(item.filename, item.is_dir(), item.file_size)
        elif extension == "7z":
            with py7zr.SevenZipFile(source) as archive:
                if archive.needs_password():
                    raise ConversionError("Архив защищён паролем.", code="archive_password")
                for item in archive.list():
                    if item.is_symlink or not (item.is_file or item.is_directory):
                        raise ConversionError(
                            "Архив содержит ссылки или специальные файлы.", code="archive_special_files"
                        )
                    add(item.filename, item.is_directory, int(item.uncompressed or 0))
        else:
            try:
                archive = (
                    tarfile.open(fileobj=source, mode="r:*")
                    if hasattr(source, "read")
                    else tarfile.open(source, "r:*")
                )
            except tarfile.ReadError:
                opener = {"gz": gzip.open, "bz2": bz2.open, "xz": lzma.open}.get(extension)
                if not opener:
                    raise ConversionError("Не удалось прочитать архив.", code="archive_read_failed") from None
                if hasattr(source, "seek"):
                    source.seek(0)
                count = 0
                with opener(source, "rb") as stream:
                    while data := stream.read(1024 * 1024):
                        check_cancelled()
                        count += len(data)
                        if count > MAX_EXPANDED:
                            raise ConversionError(
                                "После распаковки файл превышает 500 МБ.", code="archive_expanded_file_limit"
                            )
                add(single_name, False, count)
            else:
                with archive:
                    for item in archive:
                        if not (item.isfile() or item.isdir()):
                            raise ConversionError(
                                "Архив содержит ссылки или специальные файлы.", code="archive_special_files"
                            )
                        add(item.name, item.isdir(), item.size)
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(
            "Не удалось прочитать архив. Проверьте целостность и отсутствие пароля.",
            code="archive_read_protected",
        ) from exc
    return {"entries": entries, "total_size": expanded}


def selected_files(entries, selected):
    if selected is None:
        return None
    known = {entry["path"] for entry in entries}
    if not selected or len(selected) > MAX_ENTRIES or any(name not in known for name in selected):
        raise ConversionError(
            "Выберите существующие файлы или папки архива.", code="archive_selection_invalid"
        )
    directories = {entry["path"] for entry in entries if entry["directory"]}
    result = {
        entry["path"]
        for entry in entries
        if not entry["directory"]
        and any(
            entry["path"] == name or name in directories and entry["path"].startswith(name + "/")
            for name in selected
        )
    }
    if not result:
        raise ConversionError("В выбранных папках нет файлов.", code="archive_selection_empty")
    return result
