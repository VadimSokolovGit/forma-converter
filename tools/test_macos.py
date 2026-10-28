"""Run native frozen conversions and require a real Cocoa window before packaging."""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path, required=True)
    arguments = parser.parse_args()
    if sys.platform != "darwin":
        raise SystemExit("The native smoke test requires macOS.")
    from Quartz import (
        CGWindowListCopyWindowInfo,
        kCGNullWindowID,
        kCGWindowListOptionAll,
    )

    executable = arguments.app.resolve() / "Contents/MacOS/Forma"
    reports = ROOT / "storage/macos-tests"
    reports.mkdir(parents=True, exist_ok=True)
    checks = []
    result = {"passed": False, "checks": checks}
    try:
        with tempfile.TemporaryDirectory(prefix="forma-macos-") as temporary:
            folder = Path(temporary)
            environment = dict(
                os.environ,
                FORMA_STORAGE_DIR=str(folder / "profile"),
                CALIBRE_CONFIG_DIRECTORY=str(folder / "calibre-profile"),
            )
            environment["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
            for key in (
                "CALIBRE_PATH",
                "PANDOC_PATH",
                "PYPANDOC_PANDOC",
                "FFMPEG_PATH",
                "IMAGEIO_FFMPEG_EXE",
                "FORMA_TESSDATA_DIR",
                "PYTHONPATH",
            ):
                environment.pop(key, None)
            photo = folder / "Фото.png"
            Image.new("RGB", (96, 64), "navy").save(photo)
            table = folder / "table.csv"
            table.write_text("a,b\n1,2\n", encoding="utf-8")
            markdown = folder / "document.md"
            markdown.write_text("# Example\n\nOffline document.\n", encoding="utf-8")
            book = folder / "book.html"
            book.write_text("<h1>Example</h1><p>Offline ebook.</p>", encoding="utf-8")
            sound = folder / "sound.wav"
            with wave.open(str(sound), "wb") as stream:
                stream.setnchannels(1)
                stream.setsampwidth(2)
                stream.setframerate(16000)
                stream.writeframes(b"\0\0" * 8000)
            scan = folder / "scan.png"
            image = Image.new("RGB", (1600, 500), "white")
            font = ImageFont.truetype(
                "/System/Library/Fonts/Supplemental/Arial.ttf", 56
            )
            drawing = ImageDraw.Draw(image)
            drawing.text(
                (80, 70), "Русский текст документа 12345", font=font, fill="black"
            )
            drawing.text((80, 200), "English document 67890", font=font, fill="black")
            image.save(scan)
            for index, (source, target) in enumerate(
                (
                    (photo, "jpg"),
                    (photo, "pdf"),
                    (table, "json"),
                    (markdown, "html"),
                    (sound, "mp3"),
                    (book, "mobi"),
                    (scan, "txt"),
                )
            ):
                output = folder / "output" / f"{index}.{target}"
                output.parent.mkdir(exist_ok=True)
                control = folder / f"control-{index}"
                control.mkdir()
                request = control / "request.json"
                payload = {
                    "source": str(source),
                    "output": str(output),
                    "target": target,
                    "options": {},
                    "progress": str(control / "progress.json"),
                    "result": str(control / "result.json"),
                }
                request.write_text(json.dumps(payload), encoding="utf-8")
                subprocess.run(
                    [str(executable), "--conversion-worker", str(request)],
                    env=environment,
                    check=True,
                    timeout=180,
                )
                for log_file in (folder / "profile/logs").glob("*.log"):
                    shutil.copyfile(log_file, reports / log_file.name)
                converted = json.loads((control / "result.json").read_text("utf-8"))
                if converted.get("error") or converted.get("failures"):
                    print(
                        (reports / "conversion-worker.log").read_text("utf-8"),
                        flush=True,
                    )
                assert not converted.get("error") and not converted.get("failures"), (
                    converted
                )
                assert output.is_file() and output.stat().st_size, converted
                if target == "jpg":
                    assert Image.open(output).size == (96, 64)
                elif target == "pdf":
                    assert output.read_bytes().startswith(b"%PDF-")
                elif target == "json":
                    assert json.loads(output.read_text("utf-8")) == [
                        ["a", "b"],
                        ["1", "2"],
                    ]
                elif target == "txt":
                    text = output.read_text("utf-8")
                    assert "Русский" in text and "English" in text, text
                checks.append(f"Frozen {source.suffix} to {target}")
            log = reports / "launch-output.log"
            with log.open("wb") as stream:
                process = subprocess.Popen(
                    [
                        str(executable),
                        "--data-dir",
                        str(folder / "gui"),
                        "--shell-profile",
                        "jpeg",
                        "--",
                        str(photo),
                    ],
                    env=environment,
                    stdout=stream,
                    stderr=stream,
                    start_new_session=True,
                )
                try:
                    deadline = time.monotonic() + 90
                    while time.monotonic() < deadline:
                        if process.poll() is not None:
                            raise RuntimeError(
                                f"Forma exited before opening: {process.returncode}"
                            )
                        windows = CGWindowListCopyWindowInfo(
                            kCGWindowListOptionAll, kCGNullWindowID
                        )
                        window = any(
                            int(item.get("kCGWindowOwnerPID", 0)) == process.pid
                            and int(item.get("kCGWindowLayer", -1)) == 0
                            and item.get("kCGWindowBounds", {}).get("Width", 0) >= 760
                            for item in windows
                        )
                        runtime = folder / "gui/runtime.json"
                        if window and runtime.is_file():
                            address = json.loads(runtime.read_text("utf-8"))["url"]
                            with httpx.Client(trust_env=False) as client:
                                response = client.get(address)
                                response.raise_for_status()
                                assert "Forma" in response.text
                            checks.append(
                                "Native Cocoa window and bundled frontend on loopback"
                            )
                            break
                        time.sleep(0.2)
                    else:
                        raise RuntimeError(
                            "Cocoa window did not appear within 90 seconds"
                        )

                    def wait_shell_job(profile, count):
                        limit = time.monotonic() + 90
                        while time.monotonic() < limit:
                            with httpx.Client(trust_env=False) as client:
                                jobs = client.get(
                                    address.rstrip("/") + "/api/jobs"
                                ).json()
                            if len(jobs) >= count:
                                matching = [
                                    job
                                    for job in jobs
                                    if job["status"] == "done"
                                    and job["target"] == "jpg"
                                ]
                                if len(matching) >= count:
                                    return matching
                                failed = [
                                    job
                                    for job in jobs
                                    if job["status"] in ("failed", "partial")
                                ]
                                assert not failed, failed
                            time.sleep(0.3)
                        raise RuntimeError(
                            f"Shell action {profile} did not finish: {jobs}"
                        )

                    wait_shell_job("jpeg", 1)
                    checks.append(
                        "Cold CLI file-open automatically converts selected photo to JPEG"
                    )
                    subprocess.run(
                        [
                            str(executable),
                            "--data-dir",
                            str(folder / "gui"),
                            "--shell-profile",
                            "photo",
                            "--",
                            str(scan),
                        ],
                        env=environment,
                        check=True,
                        timeout=30,
                    )
                    jobs = wait_shell_job("photo", 2)
                    assert any(
                        job["options"]["quality"] == 80
                        and job["options"]["max_side"] == 1920
                        for job in jobs
                    )
                    checks.append(
                        "Hot CLI file-open reuses Cocoa window and runs photo preset"
                    )
                finally:
                    for log_file in (folder / "gui/logs").glob("*.log"):
                        shutil.copyfile(log_file, reports / ("gui-" + log_file.name))
                    inbox = folder / "gui/shell-inbox"
                    if inbox.exists():
                        (reports / "shell-inbox.json").write_text(
                            json.dumps(
                                [
                                    json.loads(p.read_text("utf-8"))
                                    for p in inbox.glob("*.json")
                                ]
                            ),
                            encoding="utf-8",
                        )
                    subprocess.run(
                        [
                            "/usr/sbin/screencapture",
                            "-x",
                            str(reports / "native-window.png"),
                        ],
                        check=False,
                    )
                    if process.poll() is None:
                        os.killpg(process.pid, signal.SIGTERM)
                        try:
                            process.wait(timeout=20)
                        except subprocess.TimeoutExpired:
                            os.killpg(process.pid, signal.SIGKILL)
                            process.wait()
            result["passed"] = True
    except Exception as error:
        result["error"] = str(error)
        raise
    finally:
        (reports / "native-smoke.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
