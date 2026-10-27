import csv
import io
import json

import pytest
from openpyxl import Workbook

from tests.conftest import result_bytes, submit


def workbook_bytes():
    book = Workbook()
    book.active.title = 'Продажи'
    book.active.append(['Город', 'Выручка'])
    book.active.append(['Москва; "центр"', 42])
    second = book.create_sheet('Расходы')
    second.append(['Статья', 'Сумма'])
    second.append(['Связь', 7])
    book.create_sheet('Пустой')
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def test_sheet_listing_and_named_export(client):
    content = workbook_bytes()
    assert client.post('/api/sheets', files={'file': ('Книга.xlsx', content)}).json() == {
        'sheets': ['Продажи', 'Расходы', 'Пустой']
    }
    job = submit(client, [('Книга.xlsx', content)], 'json', '{"sheet_name":"Расходы"}')
    assert job['status'] == 'done', job
    assert json.loads(result_bytes(client, job)) == [['Статья', 'Сумма'], ['Связь', 7]]


@pytest.mark.parametrize('target', ['csv', 'tsv', 'json'])
def test_all_sheets_have_distinct_names_and_keep_order(client, target):
    job = submit(client, [('Книга.xlsx', workbook_bytes())], target, '{"sheet_mode":"all"}')
    assert job['status'] == 'done', job
    assert [item['name'] for item in job['outputs']] == [
        f'Книга — 01 Продажи.{target}', f'Книга — 02 Расходы.{target}', f'Книга — 03 Пустой.{target}'
    ]
    data = result_bytes(client, job, 1)
    delimiter = '\t' if target == 'tsv' else ','
    rows = (json.loads(data) if target == 'json' else
            list(csv.reader(io.StringIO(data.decode('utf-8-sig')), delimiter=delimiter)))
    assert rows[1][0] == 'Связь'
    assert result_bytes(client, job, 2)


@pytest.mark.parametrize('encoding', ['utf-8-sig', 'utf-8', 'cp1251', 'utf-16'])
def test_csv_encoding_delimiter_and_quoting(client, encoding):
    job = submit(client, [('Книга.xlsx', workbook_bytes())], 'csv', json.dumps({
        'csv_delimiter': ';', 'csv_encoding': encoding
    }))
    assert job['status'] == 'done', job
    content = result_bytes(client, job)
    rows = list(csv.reader(io.StringIO(content.decode(encoding)), delimiter=';'))
    assert rows[1] == ['Москва; "центр"', '42']
    if encoding == 'utf-8-sig':
        assert content.startswith(b'\xef\xbb\xbf')
    elif encoding == 'utf-8':
        assert not content.startswith(b'\xef\xbb\xbf')


def test_missing_sheet_is_actionable_and_publishes_nothing(client):
    job = submit(client, [('Книга.xlsx', workbook_bytes())], 'csv', '{"sheet_name":"Нет такого"}')
    assert job['status'] == 'failed' and 'нет листа' in job['error']
    assert not job['outputs']


def test_invalid_options_are_rejected(client):
    for options in ({'csv_encoding': 'latin-1'}, {'csv_delimiter': 'abc'}):
        response = client.post('/api/jobs', files={'files': ('a.xlsx', workbook_bytes())},
                               data={'target': 'csv', 'options': json.dumps(options)})
        assert response.status_code == 422


def test_csv_and_sparse_json_limits_before_building_rows(tmp_path, monkeypatch):
    from app.converters import data
    from app.errors import ConversionError

    monkeypatch.setattr(data, 'MAX_ROWS', 2)
    path = tmp_path / 'large.csv'
    path.write_text('a,b\n1,2\n3,4\n', encoding='utf-8')
    with pytest.raises(ConversionError, match='слишком большая'):
        data.read_rows(path)
    monkeypatch.setattr(data, 'MAX_ROWS', 100)
    monkeypatch.setattr(data, 'MAX_CELLS', 4)
    path = tmp_path / 'sparse.json'
    path.write_text('[{"a":1},{"b":2},{"c":3}]', encoding='utf-8')
    with pytest.raises(ConversionError, match='1 млн ячеек'):
        data.read_rows(path)
