import io
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image
from pypdf import PdfReader

from app.errors import ConversionError
from app.presets import PresetInput, PresetStore
from tests.fixtures.jobs import result_bytes, submit


@pytest.fixture
def presets(client, tmp_path):
    store = PresetStore(tmp_path / 'preferences')
    client.app.state.presets = store
    return store


def test_save_reload_apply_delete(client, presets, png):
    response = client.post('/api/presets', json={
        'name': '  Мои фото  ', 'target': 'jpg', 'options': {'quality': 75, 'max_side': 32}
    })
    assert response.status_code == 201, response.text
    saved = response.json()
    assert saved['name'] == 'Мои фото'
    # A new store instance models restart, including private WebView sessions.
    restored = PresetStore(presets.path.parent)
    assert restored.list()[0].options.max_side == 32
    assert client.get('/api/presets').json() == [saved]
    job = submit(client, [('a.png', png)], saved['target'], json.dumps(saved['options']))
    assert job['status'] == 'done', job
    with Image.open(io.BytesIO(result_bytes(client, job))) as image:
        assert max(image.size) == 32
    assert client.delete(f"/api/presets/{saved['id']}").status_code == 200
    assert restored.list() == []
    assert client.delete(f"/api/presets/{saved['id']}").status_code == 404


@pytest.mark.parametrize('data', [
    {'name': '   ', 'target': 'jpg'}, {'name': 'x' * 61, 'target': 'jpg'},
    {'name': 'test', 'target': '../exe'}, {'name': 'test', 'target': 'jpg', 'options': {'quality': 999}},
])
def test_invalid_profiles_rejected(client, presets, data):
    assert client.post('/api/presets', json=data).status_code == 422
    assert presets.list() == []


def test_duplicate_concurrent_save_and_capacity(tmp_path):
    store = PresetStore(tmp_path)
    value = PresetInput(name='Фото', target='jpg')

    def save():
        try:
            return store.save(value).id
        except ConversionError:
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert sum(bool(result) for result in pool.map(lambda _: save(), range(3))) == 1
    for index in range(29):
        store.save(PresetInput(name=f'Profile {index}', target='png'))
    with pytest.raises(ConversionError, match='30'):
        store.save(PresetInput(name='Extra', target='png'))
    assert len(PresetStore(tmp_path).list()) == 30


def test_corrupt_store_not_overwritten(tmp_path):
    store = PresetStore(tmp_path)
    store.path.write_text('broken', encoding='utf-8')
    with pytest.raises(ConversionError, match='presets.json'):
        store.save(PresetInput(name='New', target='jpg'))
    assert store.path.read_text(encoding='utf-8') == 'broken'


def test_photo_print_dpi_affects_page_size_without_resizing(client, png):
    job = submit(client, [('photo.png', png)], 'pdf', '{"dpi":300,"max_side":null}')
    assert job['status'] == 'done', job
    page = PdfReader(io.BytesIO(result_bytes(client, job))).pages[0]
    assert float(page.mediabox.width) == pytest.approx(96 / 300 * 72, abs=.01)
    assert float(page.mediabox.height) == pytest.approx(64 / 300 * 72, abs=.01)
