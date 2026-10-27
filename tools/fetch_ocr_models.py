"""Воспроизводимая загрузка официальных моделей; приложение сеть не использует."""

import hashlib
import urllib.request
from pathlib import Path

COMMIT = "87416418657359cb625c412a48b6e1d6d41c29bd"
FILES = {
    "eng.traineddata": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "rus.traineddata": "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225",
    "osd.traineddata": "9cf5d576fcc47564f11265841e5ca839001e7e6f38ff7f7aacf46d15a96b00ff",
    "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
}


def main():
    folder = Path(__file__).resolve().parents[1] / "src/backend/resources/tessdata"
    folder.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        destination = folder / name
        if destination.is_file() and hashlib.sha256(destination.read_bytes()).hexdigest() == expected:
            print(f"OCR model verified: {name}")
            continue
        url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{COMMIT}/{name}"
        with urllib.request.urlopen(url, timeout=60) as response:
            content = response.read()
        if hashlib.sha256(content).hexdigest() != expected:
            raise RuntimeError(f"OCR model checksum mismatch: {name}")
        temporary = destination.with_suffix(destination.suffix + ".download")
        temporary.write_bytes(content)
        temporary.replace(destination)
        print(f"OCR model installed: {name}")


if __name__ == "__main__":
    main()
