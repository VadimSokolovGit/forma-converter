import hashlib
import io
import json
import sqlite3
import zipfile

import pytest
from domain.errors import ConversionError
from domain.input_files import FileSettings, bind_files
from domain.models import Options
from infrastructure.engines.converters import data, sqlite_tables
from openpyxl import Workbook, load_workbook

from tests.fixtures.jobs import result_bytes, submit, wait_job
from tests.fixtures.sqlite import database_file


@pytest.fixture
def database(tmp_path):
    return database_file(tmp_path / 'Магазин.sqlite')


def test_readonly_preview_quotes_and_limits(database):
    with sqlite3.connect(database) as connection:
        connection.execute('CREATE TABLE "x""; DROP TABLE products; --" (value TEXT)')
        connection.execute('CREATE VIEW hidden_view AS SELECT load_extension(\'missing\')')
        connection.executemany('INSERT INTO products VALUES (?,?,?,?)',
                               [(i, 'a' * 1000, 1, b'\x01') for i in range(30)])
    before = database.read_bytes()
    preview = sqlite_tables.inspect(database, 'products')
    assert len(preview['rows']) == 20
    assert preview['rows'][0] == [1, '=SUM(A1)', 12.5, '[BLOB]']
    assert len(preview['rows'][2][1]) == 200
    assert 'hidden_view' not in preview['tables']
    assert sqlite_tables.inspect(database, 'x"; DROP TABLE products; --')['rows'] == []
    with pytest.raises(ConversionError) as error:
        with sqlite_tables.database(database) as connection:
            connection.execute('DELETE FROM products')
    assert error.value.code == 'sqlite_read'
    assert database.read_bytes() == before
    stream = io.BytesIO(before)
    stream.seek(7)
    assert sqlite_tables.inspect(stream)['tables'] == preview['tables']
    assert stream.tell() == 7


@pytest.mark.parametrize('target', ['xlsx', 'json', 'csv', 'tsv'])
def test_export_all_and_exact_values(database, tmp_path, target):
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    outputs = data.convert(database, tmp_path / f'result.{target}', target, Options())
    if target == 'xlsx':
        book = load_workbook(outputs[0])
        try:
            assert book.sheetnames == ['products', 'Заказы', 'Пустая']
            assert book['products']['B2'].value == '=SUM(A1)'
            assert book['products']['B2'].data_type == 's'
            assert book['products']['D2'].value == 'base64:AP8='
            assert book['Заказы']['A2'].value == str(2**60 + 1)
            assert book['Пустая']['A1'].value == 'value'
        finally:
            book.close()
    else:
        assert len(outputs) == 3 and '01 products' in outputs[0].name
        if target == 'json':
            rows = json.loads(outputs[0].read_text('utf-8'))
            assert rows[2] == [2, 'Москва', None, None]
            assert rows[1][3] == 'base64:AP8='
            assert json.loads(outputs[1].read_text('utf-8'))[1][0] == 2**60 + 1
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before


@pytest.mark.parametrize('selection,code', [([], 'sqlite_selection'), (['products', 'products'],
                          'sqlite_selection'), (['products', 'missing'], 'sqlite_table_missing')])
def test_selection_failure_publishes_nothing(database, tmp_path, selection, code):
    with pytest.raises(ConversionError) as error:
        data.convert(database, tmp_path / 'result.json', 'json', Options(database_tables=selection))
    assert error.value.code == code
    assert not list(tmp_path.glob('result*'))


def test_global_export_limits_clean_up_previous_outputs(database, tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite_tables, 'MAX_ROWS', 3)
    with pytest.raises(ConversionError) as error:
        data.convert(database, tmp_path / 'result.json', 'json', Options())
    assert error.value.code == 'sqlite_limit'
    assert not list(tmp_path.glob('result*'))


def test_excel_long_cells_are_rejected_without_silent_truncation(database, tmp_path):
    with sqlite3.connect(database) as connection:
        connection.execute('UPDATE products SET name=? WHERE id=1', ('x' * 32768,))
    output = tmp_path / 'large.xlsx'
    with pytest.raises(ConversionError) as error:
        data.convert(database, output, 'xlsx', Options(database_tables=['products']))
    assert error.value.code == 'sqlite_excel_value'
    assert not output.exists()
    outputs = data.convert(database, tmp_path / 'large.json', 'json', Options(database_tables=['products']))
    assert len(json.loads(outputs[0].read_text('utf-8'))[1][1]) == 32768


def test_excel_preserves_16_digit_identifiers_as_text(database, tmp_path):
    with sqlite3.connect(database) as connection:
        connection.execute('UPDATE products SET id=? WHERE id=1', (10**15 + 1,))
    output = tmp_path / 'identifiers.xlsx'
    data.convert(database, output, 'xlsx', Options(database_tables=['products']))
    book = load_workbook(output)
    try:
        assert book.active['A2'].value == '1000000000000001'
        assert book.active['A2'].data_type == 's'
    finally:
        book.close()


def test_import_failure_leaves_no_partial_database(tmp_path, monkeypatch):
    source, output = tmp_path / 'too-big.json', tmp_path / 'bad.sqlite'
    source.write_text('[{"a":"large value"}]')
    monkeypatch.setattr(sqlite_tables, 'MAX_BYTES', 2)
    with pytest.raises(ConversionError) as error:
        data.convert(source, output, 'sqlite', Options())
    assert error.value.code == 'sqlite_limit'
    assert not output.exists() and not list(tmp_path.glob('*.partial*'))


def test_csv_import_preserves_strings_and_duplicate_headers(tmp_path):
    source, output = tmp_path / 'sqlite_test.csv', tmp_path / 'sqlite_test.sqlite'
    source.write_text('id,id,,a"b\n001,2,3,=1+1\n', encoding='utf-8')
    assert data.convert(source, output, 'sqlite', Options()) == [output]
    with sqlite3.connect(output) as connection:
        assert [row[1] for row in connection.execute('PRAGMA table_info(table_sqlite_test)')] == [
            'id', 'id_2', 'column_3', 'a"b']
        assert connection.execute('SELECT * FROM table_sqlite_test').fetchone() == ('001', '2', '3', '=1+1')
    before = output.read_bytes()
    with pytest.raises(ConversionError):
        data.convert(source, output, 'sqlite', Options())
    assert output.read_bytes() == before


def test_json_import_preserves_storage_types_and_null(tmp_path):
    source, output = tmp_path / 'types.json', tmp_path / 'types.sqlite'
    source.write_text(json.dumps([{'integer': 2**60 + 1, 'real': 1.5, 'text': '001', 'nil': None}]))
    data.convert(source, output, 'sqlite', Options())
    with sqlite3.connect(output) as connection:
        assert connection.execute('SELECT * FROM types').fetchone() == (2**60 + 1, 1.5, '001', None)
        assert connection.execute('SELECT typeof(integer),typeof(real),typeof(text),typeof(nil) '
                                  'FROM types').fetchone() == ('integer', 'real', 'text', 'null')


def test_xlsx_all_sheets_import_and_missing_sheet(tmp_path):
    source, output = tmp_path / 'book.xlsx', tmp_path / 'book.sqlite'
    book = Workbook()
    book.active.title = 'Продажи'
    book.active.append(['Название', 'Цена'])
    book.active.append(['Москва', 42])
    book.create_sheet('Пустой')
    book.save(source)
    book.close()
    data.convert(source, output, 'sqlite', Options(sheet_mode='all'))
    assert sqlite_tables.inspect(output)['tables'] == ['Продажи', 'Пустой']
    with pytest.raises(ConversionError) as error:
        data.convert(source, tmp_path / 'bad.sqlite', 'sqlite', Options(sheet_name='missing'))
    assert error.value.code == 'data_sheet_missing'
    assert not (tmp_path / 'bad.sqlite').exists()


def test_invalid_empty_and_wal_are_actionable(tmp_path):
    path = tmp_path / 'bad.db'
    path.write_bytes(b'not SQLite')
    with pytest.raises(ConversionError) as error:
        sqlite_tables.inspect(path)
    assert error.value.code == 'sqlite_invalid'
    with sqlite3.connect(tmp_path / 'empty.sqlite') as connection:
        connection.execute('PRAGMA user_version=1')
    with pytest.raises(ConversionError) as error:
        sqlite_tables.inspect(tmp_path / 'empty.sqlite')
    assert error.value.code == 'sqlite_empty'
    path = database_file(tmp_path / 'wal.db')
    content = bytearray(path.read_bytes())
    content[18:20] = b'\x02\x02'
    path.write_bytes(content)
    with pytest.raises(ConversionError) as error:
        sqlite_tables.inspect(path)
    assert error.value.code == 'sqlite_wal'


@pytest.mark.parametrize('extension', ['sqlite', 'sqlite3', 'db'])
def test_api_detection_preview_and_worker_selection(client, database, extension):
    blob = database.read_bytes()
    assert client.post('/api/inspect', files={'file': ('unknown', blob)}).json()['extension'] == 'sqlite'
    response = client.post('/api/database', params={'table': 'Заказы'},
                           files={'file': (f'source.{extension}', blob)})
    assert response.status_code == 200, response.text
    assert response.json()['rows'][0][0] == str(2**60 + 1)
    settings = {'file_settings': [{'id': 'database-a', 'database_tables': ['Заказы']}]}
    job = submit(client, [(f'source.{extension}', blob)], 'json', json.dumps(settings))
    assert job['status'] == 'done', job
    assert len(job['outputs']) == 1
    assert job['outputs'][0]['source_id'] == 'database-a'
    assert json.loads(result_bytes(client, job))[1] == [2**60 + 1, 'Тест']
    assert job['inputs'][0]['database_tables'] == ['Заказы']
    assert any(item['message_info']['code'] == 'warning_sqlite_tables' for item in job['warning_details'])


def test_api_creates_database_and_rejects_fake_db(client, tmp_path):
    for endpoint in ['/api/inspect', '/api/database']:
        response = client.post(endpoint, files={'file': ('bad.db', b'not SQLite')})
        assert response.status_code == 415
        assert response.json()['error_info']['code'] == 'sqlite_invalid'
    job = submit(client, [('input.csv', b'id,name\n001,Alice\n')], 'sqlite')
    assert job['status'] == 'done', job
    output = tmp_path / 'download.sqlite'
    output.write_bytes(result_bytes(client, job))
    preview = sqlite_tables.inspect(output)
    assert preview['table'] == 'input'
    assert preview['rows'] == [['001', 'Alice']]


def test_failed_retry_retains_table_selection(client, database):
    settings = {'file_settings': [{'id': 'database-retry', 'database_tables': ['missing']}]}
    job = submit(client, [('source.sqlite', database.read_bytes())], 'json', json.dumps(settings))
    assert job['status'] == 'failed'
    response = client.post(f"/api/jobs/{job['id']}/retry")
    assert response.status_code == 202, response.text
    retried = wait_job(client, response.json()['id'])
    assert retried['status'] == 'failed' and not retried['outputs']
    assert retried['inputs'][0]['id'] == 'database-retry'
    assert retried['inputs'][0]['database_tables'] == ['missing']


def test_native_preview_uses_granted_id_and_keeps_original(client, database):
    from desktop.bridge import DesktopApi
    from desktop.inputs import InputService

    before = database.read_bytes()
    inputs = InputService(client.app.state.store)
    record = inputs.register([str(database)])['files'][0]
    bridge = DesktopApi(None, inputs)
    result = bridge.database_tables(record['nativeId'], 'Заказы')
    assert result['ok'] and result['value']['table'] == 'Заказы'
    assert not bridge.database_tables(str(database))['ok']
    inputs.release([record['nativeId']])
    assert not bridge.database_tables(record['nativeId'])['ok']
    assert database.read_bytes() == before


def test_non_sqlite_db_remains_packable_as_an_arbitrary_file(client, tmp_path):
    from desktop.inputs import InputService

    path = tmp_path / 'other.db'
    path.write_bytes(b'Not SQLite; another database format')
    inputs = InputService(client.app.state.store)
    assert inputs.register([str(path)])['errors']
    registration = inputs.register([str(path)], allow_unknown=True)
    assert not registration['errors']
    identifier = registration['files'][0]['nativeId']
    job = inputs.convert([identifier], 'zip', {'operation': 'pack'})
    job = wait_job(client, job['id'])
    assert job['status'] == 'done', job
    with zipfile.ZipFile(io.BytesIO(result_bytes(client, job))) as archive:
        assert path.read_bytes() in [archive.read(name) for name in archive.namelist()]
    assert not any(w.get('message_info', {}).get('code') == 'warning_sqlite_tables'
                   for w in job['warning_details'])
    uploaded = submit(client, [('other.db', path.read_bytes())], 'zip', '{"operation":"pack"}')
    assert uploaded['status'] == 'done', uploaded
    inputs.release([identifier])
    assert path.read_bytes() == b'Not SQLite; another database format'


def test_non_finite_database_values_are_actionable(database, tmp_path):
    with sqlite3.connect(database) as connection:
        connection.execute('UPDATE products SET price=?', (float('inf'),))
    with pytest.raises(ConversionError) as error:
        data.convert(database, tmp_path / 'bad.json', 'json', Options(database_tables=['products']))
    assert error.value.code == 'sqlite_value'
    assert not list(tmp_path.glob('bad*'))
    with pytest.raises(ConversionError) as error:
        sqlite_tables.inspect(database, 'products')
    assert error.value.code == 'sqlite_value'


def test_bound_selection_follows_identity_not_position():
    options = Options(file_settings=[FileSettings(id='b', database_tables=['second']),
                                    FileSettings(id='a', database_tables=['first'])])
    records = bind_files(['b.sqlite', 'a.sqlite'], options, 'test')
    assert [(r.id, r.database_tables) for r in records] == [('b', ['second']), ('a', ['first'])]


def test_native_wal_reads_committed_companion_without_changing_original(client, tmp_path):
    from desktop.inputs import InputService

    path = tmp_path / 'live.sqlite'
    writer = sqlite3.connect(path)
    inputs = InputService(client.app.state.store)
    identifier = None
    try:
        assert writer.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        writer.execute('CREATE TABLE committed (value TEXT)')
        writer.execute('INSERT INTO committed VALUES (?)', ('in WAL',))
        writer.commit()
        assert path.with_name(path.name + '-wal').exists()
        before = path.read_bytes()
        record = inputs.register([str(path)])
        assert not record['errors']
        identifier = record['files'][0]['nativeId']
        assert inputs.database_tables(identifier)['rows'] == [['in WAL']]
        job = inputs.convert([identifier], 'json', {})
        job = wait_job(client, job['id'])
        assert job['status'] == 'done', job
        assert json.loads(result_bytes(client, job)) == [['value'], ['in WAL']]
        assert path.read_bytes() == before
    finally:
        if identifier:
            inputs.release([identifier])
        writer.close()
