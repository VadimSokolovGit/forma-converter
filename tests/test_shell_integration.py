import json
import os
import sys
from pathlib import Path

import pytest
from forma_desktop.inputs import InputService
from forma_desktop.shell_intake import drain, enqueue

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from shell_integrations import (
    mac_info,
    windows_compression_entries,
    windows_entries,
    windows_openwith_entries,
)


def mature(folder):
    for path in (folder / "shell-inbox").glob("*.json"):
        os.utime(path, (1, 1))


def test_multiple_invocations_coalesce_and_grant_ids(tmp_path):
    a, b = tmp_path / "файл 1.txt", tmp_path / "file2.txt"
    a.write_text("hello")
    b.write_text("world")
    enqueue(tmp_path, [a])
    enqueue(tmp_path, [b])
    enqueue(tmp_path, [a])
    mature(tmp_path)
    requests = drain(tmp_path, InputService(None))
    assert len(requests) == 1 and len(requests[0]["files"]) == 2
    assert all("nativeId" in f for f in requests[0]["files"])
    assert requests[0]["profile"] == "open"
    assert drain(tmp_path, InputService(None)) == []


def test_cold_start_and_actions_are_separate(tmp_path):
    source = tmp_path / "file.txt"
    source.write_text("test")
    enqueue(tmp_path, [source], "pdf")
    enqueue(tmp_path, [source], "photo")
    mature(tmp_path)
    requests = drain(tmp_path, InputService(None))
    assert [r["profile"] for r in requests] == ["pdf", "photo"]


def test_compression_accepts_multiple_arbitrary_files_for_archiving(tmp_path):
    first, second = tmp_path / "data.custom", tmp_path / "other.blob"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    for path in (first, second, first):
        enqueue(tmp_path, [path], "compress")
    mature(tmp_path)
    requests = drain(tmp_path, InputService(None))
    assert len(requests) == 1 and requests[0]["profile"] == "compress"
    assert not requests[0]["errors"]
    assert {file["name"] for file in requests[0]["files"]} == {first.name, second.name}
    assert all(file["nativeId"] for file in requests[0]["files"])


def test_compression_context_command_is_separate_and_quotes_file_paths():
    rows = windows_compression_entries("[#FormaExecutable]")
    assert len(rows) == 4
    assert any(
        name == "MUIVerb" and value == "Сжать через Forma" for _, name, value in rows
    )
    commands = [value for key, _, value in rows if key.endswith("\\command")]
    assert commands == ['"[#FormaExecutable]" --shell-profile compress -- "%1"']
    assert all(
        key.startswith("Software\\Classes\\*\\shell\\FormaCompress")
        for key, _, _ in rows
    )


def test_bad_requests_do_not_grant_files(tmp_path):
    enqueue(tmp_path, [tmp_path / "missing.txt"])
    mature(tmp_path)
    requests = drain(tmp_path, InputService(None))
    assert not requests[0]["files"] and requests[0]["errors"]
    with pytest.raises(ValueError):
        enqueue(tmp_path, ["file"], "run-command")
    folder = tmp_path / "shell-inbox"
    (folder / "bad.json").write_text(
        json.dumps({"profile": "open", "paths": "not a list", "created": 0})
    )
    mature(tmp_path)
    assert drain(tmp_path, InputService(None)) == []


def test_os_manifests_quote_paths_and_preserve_default_apps():
    entries = windows_entries("[#FormaExecutable]")
    commands = [value for key, name, value in entries if key.endswith("\\command")]
    assert len(commands) == 4 and all('-- "%1"' in c for c in commands)
    assert all(key.startswith("Software\\Classes\\") for key, _, _ in entries)
    info = mac_info()
    assert info["CFBundleDocumentTypes"][0]["LSHandlerRank"] == "Alternate"
    assert {s["NSUserData"] for s in info["NSServices"]} == {
        "open",
        "jpeg",
        "pdf",
        "photo",
    }


def test_native_cocoa_policy_is_scoped_to_desktop(client, monkeypatch):
    import sys

    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("FORMA_DESKTOP", "1")
    assert "'unsafe-eval'" in client.get("/").headers["content-security-policy"]
    monkeypatch.delenv("FORMA_DESKTOP")
    assert "'unsafe-eval'" not in client.get("/").headers["content-security-policy"]
    monkeypatch.setenv("FORMA_DESKTOP", "1")
    monkeypatch.setattr(sys, "platform", "win32")
    assert "'unsafe-eval'" not in client.get("/").headers["content-security-policy"]


def test_openwith_adds_candidates_without_changing_defaults():
    rows = windows_openwith_entries("[#FormaExecutable]", ["docx", "pdf", "png"])
    assert (
        "Software\\Classes\\Applications\\Forma.exe",
        "FriendlyAppName",
        "Forma",
    ) in rows
    assert ("Software\\Classes\\.docx\\OpenWithProgids", "Forma.File", "") in rows
    assert not any(key.endswith(".docx") and name is None for key, name, _ in rows)
    assert not any("UserChoice" in key for key, _, _ in rows)
    assert len([value for key, name, value in rows if key.endswith("\\command")]) == 2
