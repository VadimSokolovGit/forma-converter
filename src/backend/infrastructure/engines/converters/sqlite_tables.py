"""Bounded SQLite table interchange. Inputs are read-only; outputs are new databases."""

import base64
import math
import re
import shutil
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from domain.errors import ConversionError
from openpyxl import Workbook, load_workbook

from infrastructure.processes.execution import check_cancelled

MAGIC = b"SQLite format 3\x00"
MAX_TABLES, MAX_COLUMNS = 100, 256
MAX_ROWS, MAX_CELLS, MAX_BYTES = 100_000, 1_000_000, 64 * 1024**2


def limit():
    return ConversionError("Превышен лимит SQLite: 100 таблиц, 256 столбцов, 100 000 строк, "
                           "1 млн ячеек или 64 МБ данных на экспорт.", code="sqlite_limit")


def identifier(name):
    if not isinstance(name, str) or not name or "\x00" in name:
        raise ConversionError("Некорректное имя таблицы SQLite.", code="sqlite_table_missing",
                              parameters={"table": str(name)})
    return '"' + name.replace('"', '""') + '"'


@contextmanager
def database(source):
    """Streams are isolated uploads; paths are already granted/leased by adapters."""
    with TemporaryDirectory(prefix="forma-sqlite-") as temporary:
        if isinstance(source, (str, Path)):
            path = Path(source)
        else:
            path = Path(temporary) / "input.sqlite"
            position = source.tell()
            try:
                source.seek(0)
                with path.open("wb") as stream:
                    shutil.copyfileobj(source, stream, 1024 * 1024)
            finally:
                source.seek(position)
        with path.open("rb") as stream:
            header = stream.read(100)
        if not header.startswith(MAGIC):
            raise ConversionError("Файл не является базой SQLite.", code="sqlite_invalid")
        if header[18:20] == b"\x02\x02" and not path.with_name(path.name + "-wal").exists():
            raise ConversionError("База использует WAL. Создайте согласованную резервную копию "
                                  "SQLite в обычном режиме журнала и добавьте её.", code="sqlite_wal")
        connection = None
        try:
            connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
            if hasattr(connection, 'enable_load_extension'):
                connection.enable_load_extension(False)
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA cache_size=-2048")
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8 * 1024**2)
            connection.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, MAX_COLUMNS)
            deadline = time.monotonic() + 60
            connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
            connection.execute("BEGIN")
            yield connection
        except sqlite3.Error as exc:
            raise ConversionError("Не удалось прочитать SQLite. Проверьте целостность базы, "
                                  "отсутствие шифрования и размеры значений.", code="sqlite_read") from exc
        finally:
            if connection is not None:
                connection.close()


def tables(connection):
    names = sorted(row[1] for row in connection.execute("PRAGMA table_list")
                   if row[0] == "main" and row[2] == "table" and not row[1].lower().startswith("sqlite_"))
    if len(names) > MAX_TABLES:
        raise limit()
    if not names:
        raise ConversionError("В SQLite нет обычных пользовательских таблиц.", code="sqlite_empty")
    return names


def columns(connection, table):
    result = [(row[1], row[2]) for row in connection.execute(f"PRAGMA table_xinfo({identifier(table)})")
              if row[6] != 1]
    if len(result) > MAX_COLUMNS:
        raise limit()
    return result


def inspect(source, table=None):
    with database(source) as connection:
        names = tables(connection)
        chosen = table if table is not None else names[0]
        if chosen not in names:
            raise ConversionError("В базе нет выбранной таблицы «{table}».", code="sqlite_table_missing",
                                  parameters={"table": chosen})
        schema = columns(connection, chosen)
        expressions = []
        for name, _ in schema:
            column = identifier(name)
            expressions.append(f"CASE WHEN typeof({column})='blob' THEN '[BLOB]' "
                               f"WHEN typeof({column})='text' THEN substr({column},1,200) ELSE {column} END")
        rows = connection.execute(f"SELECT {','.join(expressions)} FROM {identifier(chosen)} LIMIT 20")
        return {"tables": names, "table": chosen,
                "columns": [{"name": name, "type": kind} for name, kind in schema],
                "rows": [[str(value) if isinstance(value, int) and abs(value) > 2**53 - 1
                          else text_value(value)
                          for value in row] for row in rows], "preview_limit": 20}


def text_value(value, *, excel=False):
    if isinstance(value, float) and not math.isfinite(value):
        raise ConversionError("SQLite: NaN и бесконечность не поддерживаются.", code="sqlite_value")
    if isinstance(value, bytes):
        value = "base64:" + base64.b64encode(value).decode("ascii")
    if excel and isinstance(value, int) and abs(value) >= 10**15:
        return str(value)
    if excel and isinstance(value, str) and (
        len(value.encode('utf-16-le')) // 2 > 32767 or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', value)
    ):
        raise ConversionError("XLSX не поддерживает часть символов или текст длиннее 32 767 знаков "
                              "в ячейке. Выберите JSON, CSV или TSV.", code="sqlite_excel_value")
    return value


def excel_title(name, used):
    base = re.sub(r"[\\/*?:\[\]\x00-\x1f]", "_", name).strip("'")[:31] or "Table"
    candidate, index = base, 1
    while candidate.casefold() in used:
        index += 1
        suffix = f"_{index}"
        candidate = base[:31 - len(suffix)] + suffix
    used.add(candidate.casefold())
    return candidate


def export(source, output, target, options):
    from infrastructure.engines.converters.data import write_rows

    outputs, row_count, cell_count, byte_count = [], 0, 0, 0
    workbook = Workbook() if target == "xlsx" else None
    if workbook:
        workbook.remove(workbook.active)
    try:
        with database(source) as connection:
            available = tables(connection)
            chosen = available if options.database_tables is None else options.database_tables
            if not chosen or len(set(chosen)) != len(chosen):
                raise ConversionError("Выберите хотя бы одну таблицу без повторов.", code="sqlite_selection")
            used = set()
            for index, table in enumerate(chosen):
                check_cancelled()
                if table not in available:
                    raise ConversionError("В базе нет выбранной таблицы «{table}».",
                                          code="sqlite_table_missing", parameters={"table": table})
                headers = [name for name, _ in columns(connection, table)]
                rows = [[text_value(name, excel=bool(workbook)) for name in headers]]
                row_count += 1
                cell_count += len(headers)
                for row in connection.execute(f"SELECT * FROM {identifier(table)}"):
                    if row_count % 1000 == 0:
                        check_cancelled()
                    row_count += 1
                    cell_count += len(row)
                    byte_count += sum(
                        len(value) if isinstance(value, bytes) else
                        len(value.encode('utf-8')) if isinstance(value, str) else 8 for value in row
                    )
                    if row_count > MAX_ROWS or cell_count > MAX_CELLS or byte_count > MAX_BYTES:
                        raise limit()
                    rows.append([text_value(value, excel=bool(workbook)) for value in row])
                if workbook:
                    sheet = workbook.create_sheet(excel_title(table, used))
                    for row in rows:
                        sheet.append(row)
                    for row in sheet:
                        for cell in row:
                            if isinstance(cell.value, str):
                                cell.data_type = 's'
                    sheet.freeze_panes = "A2"
                else:
                    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', table).strip(' .')[:70] or 'Table'
                    destination = output.with_name(
                        f"{output.stem} — {index + 1:02d} {name}.{target}"
                    )
                    outputs.extend(write_rows(rows, destination, target, options))
        if workbook:
            check_cancelled()
            workbook.save(output)
            outputs.append(output)
        return outputs
    except BaseException:
        for path in outputs:
            path.unlink(missing_ok=True)
        raise
    finally:
        if workbook:
            workbook.close()


def create(source, output, options):
    from infrastructure.engines.converters.data import read_rows, scalar

    if source.resolve() == output.resolve() or output.exists():
        raise ConversionError("Для SQLite нужен новый файл результата.", code="sqlite_output")
    datasets = []
    if source.suffix.lower() == '.xlsx':
        workbook = load_workbook(source, read_only=True, data_only=True)
        try:
            if options.sheet_mode == 'all':
                sheets = workbook.worksheets
            elif options.sheet_name:
                if options.sheet_name not in workbook.sheetnames:
                    raise ConversionError("В книге нет выбранного листа.", code="data_sheet_missing",
                                          parameters={"sheet": options.sheet_name})
                sheets = [workbook[options.sheet_name]]
            else:
                sheets = [workbook.worksheets[0]]
            if len(sheets) > MAX_TABLES:
                raise limit()
            count, byte_count, row_count = 0, 0, 0
            for sheet in sheets:
                rows = []
                for row in sheet.iter_rows(values_only=True):
                    count += len(row)
                    row_count += 1
                    byte_count += sum(len(str(v).encode('utf-8')) if v is not None else 8 for v in row)
                    if (len(row) > MAX_COLUMNS or row_count > MAX_ROWS or
                            count > MAX_CELLS or byte_count > MAX_BYTES):
                        raise limit()
                    rows.append([scalar(value) for value in row])
                datasets.append((sheet.title, rows))
        finally:
            workbook.close()
    else:
        # The staged upload source can be named 000.csv; output retains the user's name.
        datasets = [(output.stem, read_rows(source, options))]
    if len(datasets) > MAX_TABLES:
        raise limit()
    with NamedTemporaryFile(
        prefix='forma-sqlite-', suffix='.partial', dir=output.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
    connection = None
    try:
        connection = sqlite3.connect(temporary)
        with connection:
            used_tables, cells, rows_total, bytes_total = set(), 0, 0, 0
            for name, rows in datasets:
                check_cancelled()
                if name.casefold().startswith('sqlite_'):
                    name = 'table_' + name
                if name.casefold() in used_tables:
                    raise ConversionError("Имена таблиц SQLite должны различаться.", code="sqlite_selection")
                used_tables.add(name.casefold())
                width = max(1, max((len(row) for row in rows), default=0))
                if width > MAX_COLUMNS:
                    raise limit()
                headings, used_columns = [], set()
                for index in range(width):
                    value = rows[0][index] if rows and index < len(rows[0]) else None
                    base = str(value)[:255] if value is not None and str(value) else f'column_{index + 1}'
                    candidate, suffix = base, 1
                    while candidate.casefold() in used_columns:
                        suffix += 1
                        candidate = f'{base}_{suffix}'
                    used_columns.add(candidate.casefold())
                    headings.append(candidate)
                definition = ','.join(identifier(h) for h in headings)
                connection.execute(f"CREATE TABLE {identifier(name)} ({definition})")
                sql = f"INSERT INTO {identifier(name)} VALUES ({','.join('?' for _ in headings)})"
                for row in rows[1:]:
                    if rows_total % 1000 == 0:
                        check_cancelled()
                    values = [scalar(v) for v in row] + [None] * (width - len(row))
                    values = [str(v) if isinstance(v, int) and not -(2**63) <= v < 2**63 else v
                              for v in values]
                    if any(isinstance(v, float) and not math.isfinite(v) for v in values):
                        raise ConversionError("SQLite: NaN и бесконечность не поддерживаются.",
                                              code="sqlite_value")
                    rows_total += 1
                    cells += width
                    bytes_total += sum(len(v.encode('utf-8')) if isinstance(v, str) else 8 for v in values)
                    if rows_total > MAX_ROWS or cells > MAX_CELLS or bytes_total > MAX_BYTES:
                        raise limit()
                    connection.execute(sql, values)
        connection.close()
        connection = None
        check_cancelled()
        temporary.replace(output)
        return [output]
    except sqlite3.Error as exc:
        raise ConversionError("Не удалось создать таблицы SQLite. Проверьте имена и данные.",
                              code="sqlite_write") from exc
    finally:
        if connection is not None:
            connection.close()
        temporary.unlink(missing_ok=True)
        temporary.with_name(temporary.name + '-journal').unlink(missing_ok=True)


def convert(source, output, target, options):
    return create(source, output, options) if target == 'sqlite' else export(source, output, target, options)
