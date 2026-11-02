import re
import tomllib

from api.main import create_app
from infrastructure.version import __version__

from tools.build.project_metadata import application_version
from tools.build.sync_dependencies import MANIFEST


def test_release_version_is_shared_by_api_and_distribution():
    assert create_app().version == application_version() == __version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)
    metadata = tomllib.loads(MANIFEST.read_text("utf-8"))
    assert "version" not in metadata["project"]
    assert metadata["tool"]["setuptools"]["dynamic"]["version"] == {"file": "infrastructure/VERSION"}
    assert "VERSION" in metadata["tool"]["setuptools"]["package-data"]["infrastructure"]

