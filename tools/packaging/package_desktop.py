"""Упаковывает portable-папку, открывая файлы только для чтения."""

import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
folder = root / "release" / "desktop" / "Forma"
archive = root / "release" / "Forma-Windows-x64.zip"
temporary = archive.with_suffix(".zip.tmp")
with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            bundle.write(path, path.relative_to(folder.parent))
temporary.replace(archive)
print(f"Archive ready: {archive.name} ({archive.stat().st_size} bytes)")
