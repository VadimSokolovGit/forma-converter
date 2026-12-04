import json
from pathlib import Path

import pytest

from app.converters import worker
from app.execution import Cancelled
from app.models import Options


@pytest.mark.parametrize("stem", ["request", "progress", "result"])
def test_json_output_cannot_collide_with_protocol(tmp_path, stem, monkeypatch):
    source = tmp_path / f"{stem}.csv"
    source.write_text("name,value\nexample,42\n", encoding="utf-8")
    output = tmp_path / f"{stem}.json"
    # Existing data must not be deleted by protocol initialization.
    sentinel = tmp_path / "progress.json"
    sentinel.write_text('"keep"', encoding="utf-8")
    folders = []
    original = worker.run

    def observe(command, **kwargs):
        folder = Path(command[-1]).parent
        assert folder != tmp_path
        folders.append(folder)
        return original(command, **kwargs)

    monkeypatch.setattr(worker, "run", observe)
    assert worker.convert(source, output, "json", Options(), lambda _: None) == [output]
    assert json.loads(output.read_text(encoding="utf-8")) == [["name", "value"], ["example", "42"]]
    if stem != "progress":
        assert sentinel.read_text(encoding="utf-8") == '"keep"'
    assert folders and all(not folder.exists() for folder in folders)


@pytest.mark.parametrize("exception", [Cancelled, RuntimeError])
def test_protocol_cleaned_after_failure_or_cancel(tmp_path, monkeypatch, exception):
    source = tmp_path / "input.csv"
    source.write_text("a\n1\n", encoding="utf-8")
    folders = []

    def fail(command, **kwargs):
        folders.append(Path(command[-1]).parent)
        raise exception()

    monkeypatch.setattr(worker, "run", fail)
    with pytest.raises(exception):
        worker.convert(source, tmp_path / "result.json", "json", Options(), lambda _: None)
    assert folders and all(not folder.exists() for folder in folders)
