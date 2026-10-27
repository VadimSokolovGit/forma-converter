"""Обновление локальной Swagger UI из официального npm-пакета.

Не вызывается при обычном запуске. Сохраняет только три явно указанных файла.
"""

import io
import json
import tarfile
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent.parent / "src" / "frontend" / "vendor" / "swagger"
metadata = json.load(urllib.request.urlopen("https://registry.npmjs.org/swagger-ui-dist/latest", timeout=30))
archive_bytes = urllib.request.urlopen(metadata["dist"]["tarball"], timeout=60).read()
root.mkdir(parents=True, exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as archive:
    for name in ("swagger-ui-bundle.js", "swagger-ui.css", "LICENSE"):
        source = archive.extractfile("package/" + name)
        if source is None:
            raise RuntimeError(f"Нет файла {name} в официальном пакете")
        (root / name).write_bytes(source.read())
(root / "version.txt").write_text(metadata["version"] + "\n", encoding="utf-8")
print("Swagger UI:", metadata["version"])
