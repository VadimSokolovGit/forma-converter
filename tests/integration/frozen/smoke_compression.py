"""Exercise compression through the packaged worker, without opening the GUI."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src/backend"))
from app.converters import worker  # noqa: E402
from app.models import Options  # noqa: E402


def main():
    executable = ROOT / "release/desktop/Forma/Forma.exe"
    scratch = ROOT / "storage/test-results"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch, prefix="compression-frozen-") as temporary:
        root = Path(temporary)
        os.environ["FORMA_STORAGE_DIR"] = str(root / "profile")
        source = root / "original.txt"
        source.write_bytes(b"compression smoke test\n" * 1000)
        sys.frozen, sys.executable = True, str(executable)
        for target in ("zip", "7z", "tgz", "xz"):
            print("Checking frozen archive:", target, flush=True)
            folder = root / target
            folder.mkdir()
            packed = worker.convert(
                source, folder / f"original.{target}", target, Options(operation="pack"), lambda _: None
            )[0]
            destination = root / f"extract-{target}"
            destination.mkdir()
            extracted = worker.convert(
                packed, destination / "result.zip", "zip", Options(operation="extract"), lambda _: None
            )[0]
            assert extracted.read_bytes() == source.read_bytes()
        print("Frozen compression: ZIP, 7Z, TAR.GZ, TAR.XZ pack/extract round trips passed")


if __name__ == "__main__":
    main()
