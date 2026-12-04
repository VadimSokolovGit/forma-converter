import asyncio
import json
import urllib.request

import pytest
from fastapi.testclient import TestClient
from forma_desktop.server import LocalServer

from app import config
from app.main import create_app


def test_http_routes_and_creation_status_codes_are_preserved():
    schema = create_app().openapi()
    expected = {
        ("/api/formats", "get"),
        ("/api/presets", "get"),
        ("/api/presets", "post"),
        ("/api/presets/{identifier}", "delete"),
        ("/api/archive/contents", "post"),
        ("/api/editor/scan", "post"),
        ("/api/editor/source", "post"),
        ("/api/inspect", "post"),
        ("/api/sheets", "post"),
        ("/api/database", "post"),
        ("/api/preview", "post"),
        ("/api/jobs", "get"),
        ("/api/jobs", "post"),
        ("/api/jobs/{identifier}", "get"),
        ("/api/jobs/{identifier}", "delete"),
        ("/api/jobs/{identifier}/cancel", "post"),
        ("/api/jobs/{identifier}/retry", "post"),
        ("/api/jobs/{identifier}/download", "get"),
        ("/api/jobs/{identifier}/files/{file_id}", "get"),
        ("/api/jobs/{identifier}/files/{file_id}/preview", "get"),
        ("/api/jobs/{identifier}/inputs/{index}/preview", "get"),
    }
    assert {(path, method) for path, methods in schema["paths"].items() for method in methods} == expected
    assert "202" in schema["paths"]["/api/jobs"]["post"]["responses"]
    assert "202" in schema["paths"]["/api/jobs/{identifier}/retry"]["post"]["responses"]
    assert "201" in schema["paths"]["/api/presets"]["post"]["responses"]


def test_factories_have_independent_job_services_and_shutdown(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path / "settings")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "first" / "jobs")
    first, second = create_app(), create_app()
    with TestClient(first) as client:
        monkeypatch.setattr(config, "DATA_DIR", tmp_path / "second" / "jobs")
        with TestClient(second) as other:
            assert first.state.store is not second.state.store
            assert first.state.store.root != second.state.store.root
            assert client.get("/api/jobs").json() == other.get("/api/jobs").json() == []
            assert client.get("/docs").status_code == 200
            for session in (client, other):
                response = session.get("/")
                assert response.headers["cache-control"] == "no-cache"
                assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert first.state.store.scheduler.closed and second.state.store.scheduler.closed


def test_lifespan_releases_queue_on_exception(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "jobs")
    application = create_app()

    async def run():
        with pytest.raises(RuntimeError, match="test failure"):
            async with application.router.lifespan_context(application):
                raise RuntimeError("test failure")

    asyncio.run(run())
    assert application.state.store.scheduler.closed


def test_desktop_local_server_serves_assembled_api(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "jobs")
    application = create_app()
    server = LocalServer(application)
    try:
        server.start()
        with urllib.request.urlopen(server.url + "/api/jobs", timeout=5) as response:
            assert json.load(response) == []
            assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert not server.active_jobs()
    finally:
        server.close()
    assert application.state.store.scheduler.closed


def test_failed_cleaner_does_not_prevent_queue_shutdown(tmp_path, monkeypatch):
    import app.main as assembly

    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "jobs")

    async def broken_cleaner(store):
        raise RuntimeError("cleaner failed")

    monkeypatch.setattr(assembly, "cleanup_loop", broken_cleaner)
    application = create_app()

    async def run():
        with pytest.raises(RuntimeError, match="cleaner failed"):
            async with application.router.lifespan_context(application):
                await asyncio.sleep(0)

    asyncio.run(run())
    assert application.state.store.scheduler.closed
