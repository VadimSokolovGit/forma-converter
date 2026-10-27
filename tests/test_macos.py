"""Mac integration contracts, checked on Windows too without starting Finder."""

import sys
from pathlib import Path

from forma_desktop import bridge, window

from app.paths import user_data_dir


def test_mac_data_is_outside_readonly_application(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert user_data_dir({}) == tmp_path / "Library/Application Support/Forma"


def test_finder_receives_separate_path_argument(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    calls = []
    monkeypatch.setattr(bridge.subprocess, "Popen", lambda args: calls.append(args))
    path = tmp_path / "Фото с пробелами; $(example).jpg"
    bridge.open_file(path)
    bridge.reveal_file(path)
    assert calls == [["/usr/bin/open", str(path.resolve())], ["/usr/bin/open", "-R", str(path.resolve())]]


def test_mac_uses_cocoa_without_edge_runtime(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "darwin")
    import webview

    calls = []
    monkeypatch.setattr(webview, "start", lambda **kwargs: calls.append(kwargs))
    window.run_window(None, tmp_path, tmp_path / "icon.icns")
    assert calls[0]["gui"] == "cocoa"
    assert calls[0]["private_mode"] is True
