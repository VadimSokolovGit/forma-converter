"""Canonical static assets and redirects keep cached URLs usable after relocation."""

from html.parser import HTMLParser
from pathlib import Path

import pytest
from api.main import create_app
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2] / "src/frontend"


@pytest.mark.parametrize("old,new", [
    ("/js/app.js", "/app.js"),
    ("/js/theme.js", "/theme.js"),
    ("/js/docs.js", "/docs.js"),
    ("/js/shared/api.js", "/shared/api.js"),
    ("/js/features/conversion/controller.js", "/features/conversion/controller.js"),
    ("/js/features/preferences/ru-messages.js", "/shared/i18n/ru-messages.js"),
    ("/js/features/preferences/en-messages.js", "/shared/i18n/en-messages.js"),
    ("/styles/app.css", "/shared/styles/app.css"),
    ("/styles/components/base.css", "/shared/styles/components/base.css"),
])
def test_legacy_asset_redirects_preserve_queries_and_return_canonical_bytes(old, new):
    with TestClient(create_app(), follow_redirects=False) as client:
        response = client.get(old + "?cache=previous")
        assert response.status_code == 307
        assert response.headers["location"] == new + "?cache=previous"
        assert response.headers["cache-control"] == "no-cache"
        current = client.get(response.headers["location"])
        assert current.status_code == 200
        assert current.content == (ROOT / new.lstrip("/")).read_bytes()
        assert "text/css" in current.headers["content-type"] if new.endswith(".css") else (
            "javascript" in current.headers["content-type"]
        )
        assert client.head(old).status_code == 307


@pytest.mark.parametrize("url", [
    "/js/not-present.js", "/styles/not-present.css", "/js/%2e%2e/%2e%2e/pyproject.toml",
    "/styles/%2e%2e/%2e%2e/%2e%2e/pyproject.toml",
])
def test_static_aliases_do_not_expose_missing_files_or_leave_frontend(url):
    with TestClient(create_app(), follow_redirects=False) as client:
        response = client.get(url)
        assert response.status_code == 404
        assert "[project]" not in response.text
        assert "location" not in response.headers


def test_every_owned_frontend_asset_is_served_from_canonical_tree():
    class Links(HTMLParser):
        urls = []

        def handle_starttag(self, tag, attrs):
            for key, value in attrs:
                if key in {"src", "href"} and value.startswith("/") and value != "/":
                    self.urls.append(value)

    with TestClient(create_app()) as client:
        for html in ("index.html", "api.html"):
            parser = Links()
            parser.urls = []
            parser.feed((ROOT / html).read_text("utf-8"))
            for url in parser.urls:
                assert not url.startswith(("/js/", "/styles/"))
                assert client.get(url).content == (ROOT / url.lstrip("/")).read_bytes()
        for folder in ("features", "shared"):
            for source in (ROOT / folder).rglob("*"):
                if source.is_file():
                    response = client.get("/" + source.relative_to(ROOT).as_posix())
                    assert response.status_code == 200
                    assert response.content == source.read_bytes()
