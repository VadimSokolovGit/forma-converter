"""Из корня проекта: python src/backend/run.py. Доступ только на этом компьютере."""

import argparse
import json
import threading
import urllib.error
import urllib.request
import webbrowser

import uvicorn


def already_running(url: str) -> bool:
    """Повторный запуск открывает существующий конвертер, не занимает порт второй раз."""
    try:
        with urllib.request.urlopen(f"{url}/api/formats", timeout=2) as response:
            catalog = json.load(response)
        return isinstance(catalog, dict) and "png" in catalog.get("conversions", {}) and "groups" in catalog
    except (OSError, ValueError, urllib.error.URLError):
        return False


def main():
    parser = argparse.ArgumentParser(description="Forma — локальный конвертер файлов")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    arguments = parser.parse_args()
    url = f"http://127.0.0.1:{arguments.port}"
    if already_running(url):
        if not arguments.no_browser:
            webbrowser.open(url)
        return
    if not arguments.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run("api.main:app", host="127.0.0.1", port=arguments.port)


if __name__ == "__main__":
    main()
