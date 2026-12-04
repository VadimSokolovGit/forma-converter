import base64
import io

from PIL import Image
from pypdf import PdfWriter

from app.jobs import JobStore
from tests.fixtures.jobs import submit


def test_original_survives_success_and_restart_with_provenance(client, png):
    job = submit(client, [('Первый.png', png), ('Второй.png', png)], 'jpg')
    assert job['input_retained']
    assert [item['source_index'] for item in job['outputs']] == [0, 1]
    assert client.get(f"/api/jobs/{job['id']}/inputs/1/preview").json()['pages'][0]['width'] == 96
    store = JobStore(client.app.state.store.root)
    try:
        restored = store.get(job['id'])
        assert restored.input_retained and not restored.retry_available
        assert store._sources(restored)[0].read_bytes() == png
    finally:
        store.close()


def test_arbitrary_pdf_page_and_zoom(client):
    writer = PdfWriter()
    for index in range(6):
        writer.add_blank_page(width=300 + index, height=200)
    content = io.BytesIO()
    writer.write(content)
    job = submit(client, [('Six.pdf', content.getvalue())], 'png')
    assert job['outputs'][5]['source_page'] == 5
    url = f"/api/jobs/{job['id']}/inputs/0/preview?page=5&zoom=3"
    data = client.get(url).json()
    assert data['page_count'] == 6 and data['pages'][0]['number'] == 6
    with Image.open(io.BytesIO(base64.b64decode(data['pages'][0]['image'].split(',')[1]))) as image:
        assert image.width == 2400
    assert client.get(url.replace('page=5', 'page=9')).status_code == 400
    assert client.get(url.replace('zoom=3', 'zoom=999')).status_code == 422


def test_retained_originals_share_retry_quota(client, png, monkeypatch):
    monkeypatch.setattr('app.job_history.MAX_RETRY_BYTES', len(png) + 1)
    first = submit(client, [('a.png', png)], 'jpg')
    second = submit(client, [('b.png', png)], 'jpg')
    assert client.get(f"/api/jobs/{first['id']}/inputs/0/preview").status_code == 410
    assert client.get(f"/api/jobs/{second['id']}/inputs/0/preview").status_code == 200
    assert client.get(f"/api/jobs/{first['id']}/files/0000/preview").status_code == 200


def test_original_indices_do_not_expose_arbitrary_files(client, png):
    job = submit(client, [('a.png', png)], 'jpg')
    assert client.get(f"/api/jobs/{job['id']}/inputs/-1/preview").status_code == 404
    assert client.get(f"/api/jobs/{job['id']}/inputs/9/preview").status_code == 404
    assert client.get('/api/jobs/unknown/inputs/0/preview').status_code == 404
