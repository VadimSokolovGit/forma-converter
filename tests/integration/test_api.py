import io
import time

from pypdf import PdfReader

from app import config
from app.jobs import JobStore
from app.models import Job
from tests.fixtures.jobs import result_bytes, submit


def test_static_and_catalog(client):
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/vendor/swagger/swagger-ui-bundle.js").status_code == 200
    assert client.get("/shared/styles/app.css").status_code == 200
    assert client.get("/shared/styles/tokens.css").status_code == 200
    assert client.get("/shared/styles/api.css").status_code == 200
    assert client.get("/app.js").status_code == 200
    assert "forma" in client.get("/").text
    catalog = client.get("/api/formats").json()
    assert len(catalog["conversions"]) > 40
    assert any(item["extension"] == "pdf" for item in catalog["conversions"]["docx"])
    assert "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]


def test_rejects_invalid_uploads(client, png):
    for filename, content, target in [
        ("x.exe", b"x", "pdf"),
        ("x.png", b"", "pdf"),
        ("x.png", png, "../pdf"),
        ("x.mp3", b"x", "docx"),
    ]:
        result = client.post("/api/jobs", files={"files": (filename, content)}, data={"target": target})
        assert result.status_code == 400, result.text
    assert not client.app.state.store.jobs


def test_options_validation(client, png):
    response = client.post(
        "/api/jobs", files={"files": ("x.png", png)}, data={"target": "pdf", "options": '{"dpi": 2000}'}
    )
    assert response.status_code == 422


def test_cross_origin_and_host(client, png):
    response = client.post(
        "/api/jobs",
        headers={"Origin": "https://example.com"},
        files={"files": ("x.png", png)},
        data={"target": "pdf"},
    )
    assert response.status_code == 403
    assert client.get("/api/formats", headers={"Host": "evil.example"}).status_code == 400


def test_request_size_before_multipart_parsing(client):
    result = client.post(
        "/api/jobs", content=b"", headers={"content-length": str(config.MAX_REQUEST_BYTES + 1)}
    )
    assert result.status_code == 413


def test_corrupted_image_is_reported_and_cleaned(client):
    job = submit(client, [("broken.png", b"not an image")], "pdf")
    assert job["status"] == "failed"
    folder = client.app.state.store.root / job["id"]
    assert (folder / "input").exists()
    assert job["retry_available"] and job["error_action"]
    assert client.get(f"/api/jobs/{job['id']}/download").status_code == 409


def test_filename_paths_and_deletion(client, png):
    job = submit(client, [("../../Фото.png", png)], "pdf")
    assert job["names"] == ["Фото.png"]
    assert result_bytes(client, job).startswith(b"%PDF")
    assert client.get(f"/api/jobs/{job['id']}/files/unknown").status_code == 404
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 200
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404


def test_history_survives_restart(client, png):
    job = submit(client, [("file.png", png)], "pdf")
    store = JobStore(client.app.state.store.root)
    try:
        assert store.get(job["id"]).status == "done"
    finally:
        store.close()


def test_expired_jobs_and_interrupted_jobs(tmp_path):
    root = tmp_path / "jobs"
    store = JobStore(root)
    identifier = store.reserve()
    job = Job(id=identifier, target="pdf", names=["test.png"], created_at=time.time(), status="running")
    store.jobs[identifier] = job
    store._save(job)
    store.close()
    recovered = JobStore(root)
    try:
        assert recovered.get(identifier).status == "failed"
        recovered.update(identifier, finished_at=time.time() - config.RESULT_TTL_SECONDS - 1)
        recovered.cleanup()
        assert recovered.get(identifier) is None
        assert not (root / identifier).exists()
    finally:
        recovered.close()


def test_orphan_upload_is_removed_on_startup(tmp_path):
    root = tmp_path / "jobs"
    abandoned = root / ("a" * 32) / "input"
    abandoned.mkdir(parents=True)
    (abandoned / "upload.png").write_bytes(b"interrupted")
    store = JobStore(root)
    try:
        assert not abandoned.parent.exists()
    finally:
        store.close()


def test_file_limit(client, png):
    result = client.post(
        "/api/jobs", files=[("files", (f"{n}.png", png)) for n in range(21)], data={"target": "pdf"}
    )
    assert result.status_code == 400


def test_inspect_image_without_extension(client, png):
    response = client.post("/api/inspect", files={"file": ("Снимок", png)})
    assert response.status_code == 200, response.text
    assert response.json() == {"name": "Снимок.png", "extension": "png", "mime": "image/png"}
    assert client.app.state.store.list_jobs() == []


def test_extensionless_png_converts_to_pdf(client, png):
    job = submit(client, [("Без расширения", png)], "pdf")
    assert job["status"] == "done", job
    assert job["names"] == ["Без расширения.png"]
    assert len(PdfReader(io.BytesIO(result_bytes(client, job))).pages) == 1


def test_inspect_unknown_content_gives_actionable_error(client):
    response = client.post("/api/inspect", files={"file": ("Без расширения", b"unknown binary\x00\xff")})
    assert response.status_code == 400
    assert "расширение" in response.json()["detail"]


def test_inspect_png_with_unknown_suffix(client, png):
    response = client.post("/api/inspect", files={"file": ("Снимок.blob", png)})
    assert response.status_code == 200
    assert response.json()["name"] == "Снимок.blob.png"
