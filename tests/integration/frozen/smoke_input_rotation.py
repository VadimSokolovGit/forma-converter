"""Verify per-file rotation in the shipped Windows worker, without installing it."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src/backend"))

from app.converters import worker  # noqa: E402
from app.models import Options  # noqa: E402


def main():
    with TemporaryDirectory(
        dir=ROOT / "storage/test-results", prefix="rotation-frozen-"
    ) as temporary:
        folder = Path(temporary)
        source = folder / "original.png"
        image = Image.new("RGB", (60, 40), "blue")
        image.paste("red", (0, 0, 30, 20))
        image.save(source)
        original = source.read_bytes()
        angles = [90, 0, 270, 180]
        items = []
        for index in range(4):
            output = folder / str(index)
            output.mkdir()
            items.append((source, output / "result.png"))
        sys.frozen = True
        sys.executable = str(ROOT / "release/desktop/Forma/Forma.exe")
        result = worker.convert_many(
            items, "png", Options(input_rotations=angles), lambda _: None
        )
        assert not result.failures and len(result) == 4
        for path, angle in zip(result, angles, strict=True):
            with Image.open(path) as actual:
                expected = image.rotate(-angle, expand=True)
                assert (
                    actual.size == expected.size
                    and actual.tobytes() == expected.tobytes()
                )
        assert source.read_bytes() == original
        pdf = folder / "source.pdf"
        with PdfWriter() as writer:
            writer.add_blank_page(width=300, height=100)
            writer.write(pdf)
        output = folder / "pdf"
        output.mkdir()
        paths = worker.convert(
            pdf,
            output / "turned.pdf",
            "pdf",
            Options(input_rotations=[90]),
            lambda _: None,
        )
        page = PdfReader(paths[0]).pages[0]
        assert page.rotation == 90 and tuple(page.mediabox) == (0, 0, 300, 100)
        print(
            "Frozen rotation passed: four independent image angles, unchanged original and vector PDF turn"
        )


if __name__ == "__main__":
    main()
