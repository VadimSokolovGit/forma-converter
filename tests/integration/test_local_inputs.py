import struct
import threading

import pytest
from forma_desktop.inputs import InputService

from app.converters import worker
from app.errors import ConversionError
from app.execution import check_cancelled
from app.local_files import MIB
from tests.fixtures.jobs import wait_job
from tests.fixtures.spreadsheets import workbook_bytes


def native(client, path):
    service = InputService(client.app.state.store)
    result = service.register([str(path)])
    assert not result['errors'], result
    return service, result['files'][0]['nativeId']


def test_native_file_no_copy_and_never_deleted(client, tmp_path, png, monkeypatch):
    source = tmp_path / 'Оригинал.PNG'
    source.write_bytes(png)
    service, identifier = native(client, source)
    original = worker.run

    def observe(command, **kwargs):
        import json
        from pathlib import Path

        request = json.loads(Path(command[-1]).read_text(encoding='utf-8'))
        assert request['items'][0]['source'] == str(source.resolve())
        return original(command, **kwargs)

    monkeypatch.setattr(worker, 'run', observe)
    job = service.convert([identifier], 'jpg', {})
    done = wait_job(client, job['id'])
    assert done['status'] == 'done', done
    assert not (client.app.state.store.root / job['id'] / 'input').exists()
    client.app.state.store.delete(job['id'])
    assert source.read_bytes() == png


def test_native_large_audio_over_http_limit(client, tmp_path):
    source = tmp_path / 'Большой.wav'
    length = 104 * MIB
    with source.open('wb') as handle:
        handle.write(struct.pack('<4sI4s4sIHHIIHH4sI', b'RIFF', length + 36, b'WAVE', b'fmt ',
                                 16, 1, 1, 48000, 96000, 2, 16, b'data', length))
        handle.truncate(length + 44)
    service, identifier = native(client, source)
    job = service.convert([identifier], 'flac', {})
    done = wait_job(client, job['id'], timeout=90)
    assert done['status'] == 'done', done
    assert source.stat().st_size == length + 44


def test_native_sheet_list_and_export(client, tmp_path):
    path = tmp_path / 'Книга.xlsx'
    path.write_bytes(workbook_bytes())
    service, identifier = native(client, path)
    assert service.sheets(identifier)['sheets'] == ['Продажи', 'Расходы', 'Пустой']
    job = service.convert([identifier], 'csv', {'sheet_mode': 'all', 'csv_encoding': 'cp1251'})
    assert len(wait_job(client, job['id'])['outputs']) == 3


def test_native_uppercase_markup(client, tmp_path):
    path = tmp_path / 'Текст.HTML'
    path.write_text('<h1>Проверка</h1><p>Русский текст</p>', encoding='utf-8')
    service, identifier = native(client, path)
    job = service.convert([identifier], 'txt', {})
    assert wait_job(client, job['id'])['status'] == 'done'


def test_modified_during_conversion_does_not_publish_results(client, tmp_path, png, monkeypatch):
    path = tmp_path / 'Фото.png'
    path.write_bytes(png)
    service, identifier = native(client, path)

    def changed(items, *args):
        items[0][1].write_bytes(png)
        path.write_bytes(png + b'user modification')
        return [items[0][1]]

    monkeypatch.setattr(worker, 'convert_many', changed)
    job = service.convert([identifier], 'jpg', {})
    result = wait_job(client, job['id'])
    assert result['status'] == 'failed' and not result['outputs']
    assert not result['retry_available'] and result['error_code'] == 'source_changed'
    assert path.read_bytes() == png + b'user modification'


def test_native_extensionless_image_keeps_original_name(client, tmp_path, png):
    path = tmp_path / 'Без расширения'
    path.write_bytes(png)
    service, identifier = native(client, path)
    assert service.preview(identifier)['kind'] == 'image'
    job = service.convert([identifier], 'jpg', {})
    assert wait_job(client, job['id'])['status'] == 'done'
    assert path.read_bytes() == png


def test_native_bridge_uses_dialog_grants(client, tmp_path, png, monkeypatch):
    from types import SimpleNamespace

    from forma_desktop.bridge import DesktopApi
    from forma_desktop.results import ResultService

    path = tmp_path / 'Фото.png'
    path.write_bytes(png)
    service = InputService(client.app.state.store)
    bridge = DesktopApi(ResultService(client.app.state.store, tmp_path / 'profile'), service)
    monkeypatch.setattr(bridge, '_window', SimpleNamespace(create_file_dialog=lambda *a, **k: [str(path)]))
    response = bridge.choose_files()
    assert response['ok'] and response['value']['files'][0]['name'] == 'Фото.png'
    identifier = response['value']['files'][0]['nativeId']
    assert bridge.preview_input(identifier)['ok']
    result = bridge.convert_local([identifier], 'jpg', {})
    assert result['ok']
    assert wait_job(client, result['value']['id'])['status'] == 'done'
    assert bridge.release_inputs([identifier])['ok']
    assert not bridge.preview_input(identifier)['ok']


def test_native_cancel_and_retry_preserve_original(client, tmp_path, png, monkeypatch):
    path = tmp_path / 'Фото.png'
    path.write_bytes(png)
    service, identifier = native(client, path)
    entered = threading.Event()
    original = worker.convert_many

    def slow(*args):
        entered.set()
        while True:
            check_cancelled()
            threading.Event().wait(.01)

    monkeypatch.setattr(worker, 'convert_many', slow)
    job = service.convert([identifier], 'jpg', {})
    assert entered.wait(5)
    client.app.state.store.cancel(job['id'])
    cancelled = wait_job(client, job['id'])
    assert cancelled['status'] == 'cancelled' and cancelled['retry_available']
    monkeypatch.setattr(worker, 'convert_many', original)
    retry = client.app.state.store.retry(job['id'])
    assert wait_job(client, retry.id)['status'] == 'done'
    assert path.read_bytes() == png


def test_modified_deleted_and_unknown_grants_rejected(client, tmp_path, png):
    path = tmp_path / 'Фото.png'
    path.write_bytes(png)
    service, identifier = native(client, path)
    path.write_bytes(png + b'changed')
    with pytest.raises(ConversionError, match='изменился'):
        service.convert([identifier], 'jpg', {})
    path.unlink()
    with pytest.raises(ConversionError, match='недоступен'):
        service.convert([identifier], 'jpg', {})
    with pytest.raises(ConversionError, match='не выбран'):
        service.convert([str(path)], 'jpg', {})


def test_disk_space_and_memory_admission(client, tmp_path, png, monkeypatch):
    from app import local_files

    path = tmp_path / 'Фото.png'
    path.write_bytes(png)
    service, identifier = native(client, path)
    from types import SimpleNamespace

    monkeypatch.setattr(local_files.shutil, 'disk_usage', lambda _: SimpleNamespace(free=0))
    with pytest.raises(ConversionError, match='Недостаточно места'):
        service.convert([identifier], 'jpg', {})
    monkeypatch.setattr(local_files.psutil, 'virtual_memory', lambda: SimpleNamespace(available=2 * 1024**3))
    assert local_files.file_limit('xlsx') < local_files.file_limit('mp4')
