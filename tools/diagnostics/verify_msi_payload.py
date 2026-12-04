"""Verify the embedded offline WebView2 CAB without executing its installer."""

import argparse
import ctypes
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def extract_stream(package, name, destination):
    api = ctypes.WinDLL("msi", use_last_error=True)
    handle = ctypes.c_uint
    api.MsiOpenDatabaseW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(handle)]
    api.MsiDatabaseOpenViewW.argtypes = [handle, ctypes.c_wchar_p, ctypes.POINTER(handle)]
    api.MsiViewExecute.argtypes = [handle, handle]
    api.MsiViewFetch.argtypes = [handle, ctypes.POINTER(handle)]
    api.MsiRecordReadStream.argtypes = [handle, ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
    api.MsiCloseHandle.argtypes = [handle]
    database, view, record = handle(), handle(), handle()

    def check(code):
        if code:
            raise OSError(code, "Windows Installer stream read failed")

    try:
        check(api.MsiOpenDatabaseW(str(package.resolve()), None, ctypes.byref(database)))
        check(
            api.MsiDatabaseOpenViewW(
                database, "SELECT `Data` FROM `_Streams` WHERE `Name`='" + name + "'", ctypes.byref(view)
            )
        )
        check(api.MsiViewExecute(view, 0))
        check(api.MsiViewFetch(view, ctypes.byref(record)))
        buffer = ctypes.create_string_buffer(1024 * 1024)
        with destination.open("wb") as output:
            while True:
                size = ctypes.c_uint(len(buffer))
                check(api.MsiRecordReadStream(record, 1, buffer, ctypes.byref(size)))
                if not size.value:
                    break
                output.write(buffer.raw[: size.value])
    finally:
        for value in (record, view, database):
            if value.value:
                api.MsiCloseHandle(value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    arguments = parser.parse_args()
    manifest = json.loads((ROOT / "config/webview2-runtime.json").read_text("utf-8"))
    folder = ROOT / "storage/test-results"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="msi-cab-", dir=folder) as temporary:
        work = Path(temporary)
        cabinet = work / "webview.cab"
        extract_stream(arguments.package, "webview.cab", cabinet)
        extracted = work / "extracted"
        extracted.mkdir()
        subprocess.run(
            ["expand.exe", str(cabinet), "-F:*", str(extracted)], check=True, stdout=subprocess.DEVNULL
        )
        files = list(extracted.iterdir())
        assert len(files) == 1 and files[0].is_file(), "Unexpected WebView2 cabinet members"
        payload = files[0]
        with payload.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        assert digest == manifest["sha256"], "Embedded WebView2 hash mismatch"
        print(
            json.dumps(
                {
                    "passed": True,
                    "embedded_webview_sha256": digest,
                    "bytes": payload.stat().st_size,
                    "installer_executed": False,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
