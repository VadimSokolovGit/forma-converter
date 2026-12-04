"""Only integration tests create a web application and image fixture."""

import io

import pytest
from fastapi.testclient import TestClient
from infrastructure import config
from PIL import Image


@pytest.fixture
def client(tmp_path, monkeypatch):
    from api.main import create_app

    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "jobs")
    with TestClient(create_app()) as session:
        yield session


@pytest.fixture
def png():
    buffer = io.BytesIO()
    Image.new("RGBA", (96, 64), (210, 100, 50, 120)).save(buffer, "PNG")
    return buffer.getvalue()
