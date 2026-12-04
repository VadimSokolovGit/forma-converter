"""Табличные данные: CSV/TSV/JSON ↔ XLSX. Без собственных парсеров Office."""

import csv
import io
import json
import re
import threading
from pathlib import Path

from domain.errors import ConversionError
from domain.models import Options
from openpyxl import Workbook, load_workbook

from infrastructure.files.inspection import source_extension

MAX_ROWS = 100_000
MAX_CELLS = 1_000_000
_sheet_slots = threading.BoundedSemaphore(2)


def read_text(source: Path) -> str:
    data = source.read_bytes()
    for encoding in ("utf-8-sig", "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeError:
            continue
    raise ConversionError(
        "Не удалось прочитать кодировку. Сохраните файл в UTF-8.", code="data_encoding_read"
    )


def read_rows(source: Path, options: Options | None = None) -> list[list]:
    ext = source.suffix.lower()
    if ext == ".xlsx":
        workbook = load_workbook(source, read_only=True, data_only=True)
        try:
            rows = []
            count = 0
            sheet = workbook[options.sheet_name] if options and options.sheet_name else workbook.worksheets[0]
            for row in sheet.iter_rows(values_only=True):
                count += len(row)
                if len(rows) >= MAX_ROWS or count > MAX_CELLS:
                    raise ConversionError(
                        "Таблица слишком большая: максимум 100 000 строк и 1 млн ячеек.",
                        code="data_table_limit",
                    )
                rows.append(list(row))
            return rows
        finally:
            workbook.close()
    text = read_text(source)
    if ext == ".json":
        value = json.loads(text)
        if not isinstance(value, list) or not value:
            raise ConversionError(
                "Для таблицы нужен непустой JSON-массив объектов или массивов.", code="data_json_array"
            )
        if len(value) > MAX_ROWS:
            raise ConversionError("Таблица слишком большая: максимум 100 000 строк.", code="data_rows_limit")
        if all(isinstance(item, dict) for item in value):
            keys = list(dict.fromkeys(key for item in value for key in item))
            if (len(value) + 1) * len(keys) > MAX_CELLS:
                raise ConversionError(
                    "Таблица слишком большая: максимум 1 млн ячеек.", code="data_cells_limit"
                )
            rows = [keys, *[[item.get(key) for key in keys] for item in value]]
        elif all(isinstance(item, list) for item in value):
            rows = value
        else:
            raise ConversionError(
                "Все строки JSON должны быть объектами либо массивами одного типа.",
                code="data_json_row_types",
            )
    else:
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel_tab if ext == ".tsv" else csv.excel
        rows, count = [], 0
        for row in csv.reader(io.StringIO(text), dialect):
            count += len(row)
            if len(rows) >= MAX_ROWS or count > MAX_CELLS:
                raise ConversionError(
                    "Таблица слишком большая: максимум 100 000 строк и 1 млн ячеек.", code="data_table_limit"
                )
            rows.append(row)
    if len(rows) > MAX_ROWS or sum(map(len, rows)) > MAX_CELLS:
        raise ConversionError(
            "Таблица слишком большая: максимум 100 000 строк и 1 млн ячеек.", code="data_table_limit"
        )
    return rows


def scalar(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def convert(source: Path, output: Path, target: str, options: Options) -> list[Path]:
    if source_extension(source) in ("sqlite", "sqlite3", "db") or target == "sqlite":
        from infrastructure.engines.converters import sqlite_tables

        return sqlite_tables.convert(source, output, target, options)
    if source_extension(source) == "xlsx" and target in ("csv", "tsv", "json"):
        return export_sheets(source, output, target, options)
    rows = [[scalar(value) for value in row] for row in read_rows(source, options)]
    return write_rows(rows, output, target, options)


def write_rows(rows, output, target, options):
    if not rows:
        raise ConversionError("В таблице нет данных.", code="data_empty")
    if target == "xlsx":
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Данные"
        for row in rows:
            sheet.append(row)
        for row in sheet:
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # Текст пользователя не превращается в формулу Excel.
        sheet.freeze_panes = "A2"
        workbook.save(output)
        workbook.close()
    elif target == "json":
        # Массив массивов сохраняет повторяющиеся и пустые заголовки без потери данных.
        output.write_text(json.dumps(rows, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    else:
        try:
            with output.open("w", encoding=options.csv_encoding, errors="strict", newline="") as handle:
                delimiter = "\t" if target == "tsv" else options.csv_delimiter
                csv.writer(handle, delimiter=delimiter).writerows(rows)
        except UnicodeEncodeError as exc:
            output.unlink(missing_ok=True)
            raise ConversionError(
                "Выбранная кодировка не поддерживает часть символов. Выберите UTF-8.",
                code="data_encoding_write",
            ) from exc
    return [output]


def sheet_names(source) -> list[str]:
    with _sheet_slots:
        workbook = load_workbook(source, read_only=True, data_only=True)
        try:
            return workbook.sheetnames
        finally:
            workbook.close()


def export_sheets(source, output, target, options):
    stream = source.open("rb")
    try:
        workbook = load_workbook(stream, read_only=True, data_only=True)
    except BaseException:
        stream.close()
        raise
    try:
        if options.sheet_mode == "all":
            sheets = workbook.worksheets
        elif options.sheet_name:
            if options.sheet_name not in workbook.sheetnames:
                raise ConversionError(
                    f"В книге нет листа «{options.sheet_name}». Выберите лист из списка.",
                    code="data_sheet_missing",
                    parameters={"sheet": options.sheet_name},
                )
            sheets = [workbook[options.sheet_name]]
        else:
            sheets = [workbook.worksheets[0]]
        outputs, cells, row_count = [], 0, 0
        for index, sheet in enumerate(sheets):
            rows = []
            for row in sheet.iter_rows(values_only=True):
                cells += len(row)
                row_count += 1
                if row_count > MAX_ROWS or cells > MAX_CELLS:
                    raise ConversionError(
                        "Таблица слишком большая: максимум 100 000 строк и 1 млн ячеек на экспорт.",
                        code="data_export_limit",
                    )
                rows.append([scalar(value) for value in row])
            # A numbered prefix prevents collisions after sanitizing sheet names.
            name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", sheet.title).strip(" .")[:70] or "Лист"
            destination = (
                output.with_name(f"{output.stem} — {index + 1:02d} {name}.{target}")
                if options.sheet_mode == "all"
                else output
            )
            if not rows:
                rows = [[None]]  # Preserve empty sheets as separate, valid files.
            outputs.extend(write_rows(rows, destination, target, options))
        return outputs
    finally:
        workbook.close()
        stream.close()
