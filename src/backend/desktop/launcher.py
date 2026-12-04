"""Windows-приложение: python src/backend/desktop.py или собранный Forma.exe."""

import argparse
import faulthandler
import json
import logging
import multiprocessing
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from infrastructure.paths import user_data_dir
from infrastructure.version import __version__

_native_trace = None


def configure_logging(storage: Path, filename: str = "desktop.log") -> None:
    global _native_trace
    logs = storage / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    _native_trace = (logs / "native-crash.log").open("a", encoding="utf-8")
    faulthandler.enable(file=_native_trace)
    handler = RotatingFileHandler(logs / filename, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    # У --windowed сборки стандартных потоков нет. Библиотеки могут писать предупреждения.
    if sys.stderr is None or sys.stdout is None:
        stream = (logs / "console.log").open("a", encoding="utf-8", buffering=1)
        if sys.stderr is None:
            sys.stderr = stream
        if sys.stdout is None:
            sys.stdout = stream


def run_office_worker(arguments: list[str]) -> int:
    # Этот режим исполняется тем же .exe и никогда не создаёт окно приложения.
    configure_logging(Path(os.environ.get("FORMA_STORAGE_DIR", user_data_dir())), "office-worker.log")
    try:
        from infrastructure.workers.office import main as convert

        convert(*arguments)
        return 0
    except Exception:
        logging.exception("Office worker failed")
        return 1


def run_pdf_word_worker(arguments: list[str]) -> int:
    configure_logging(Path(os.environ.get("FORMA_STORAGE_DIR", user_data_dir())), "pdf-word-worker.log")
    try:
        from infrastructure.workers.pdf_word import main as convert

        convert(*arguments)
        return 0
    except Exception:
        logging.exception("PDF to Word worker failed")
        return 1


def main() -> int:
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1] == "--office-worker":
        return run_office_worker(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "--pdf-word-worker":
        return run_pdf_word_worker(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "--ocr-worker":
        configure_logging(Path(os.environ.get("FORMA_STORAGE_DIR", user_data_dir())), "ocr-worker.log")
        from infrastructure.workers.ocr import main as recognize

        return recognize(*sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "--scan-worker":
        from infrastructure.workers.scan import main as process_scan

        return process_scan(*sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "--conversion-worker":
        configure_logging(Path(os.environ.get("FORMA_STORAGE_DIR", user_data_dir())), "conversion-worker.log")
        from infrastructure.workers.conversion import main as convert

        return convert(*sys.argv[2:])
    parser = argparse.ArgumentParser(description="Forma Desktop")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--data-dir", type=Path, help="Папка истории, результатов и журналов")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument(
        "--shell-profile", choices=["open", "jpeg", "pdf", "photo", "compress"], default="open"
    )
    parser.add_argument("files", nargs="*", help="Files selected in Explorer or Finder")
    arguments = parser.parse_args()
    storage = (arguments.data_dir or user_data_dir()).resolve()
    os.environ["FORMA_DESKTOP"] = "1"
    os.environ["FORMA_STORAGE_DIR"] = str(storage)
    configure_logging(storage)

    from desktop.instance import SingleInstance
    from desktop.window import create_window, run_window, show_error

    if arguments.files:
        from desktop.shell_intake import enqueue

        enqueue(storage, arguments.files, arguments.shell_profile)
    instance = SingleInstance(storage)
    if not instance.primary:
        instance.focus_existing()
        instance.close()
        return 0
    if sys.platform == "darwin":
        from desktop.macos_services import install

        install(storage)
    server = None
    runtime_path = storage / "runtime.json"
    try:
        from api.main import create_app
        from infrastructure.config import FRONTEND_DIR

        from desktop.server import LocalServer

        server = LocalServer(create_app())
        server.start()
        runtime_path.write_text(
            json.dumps(
                {"pid": os.getpid(), "url": server.url, "frozen": bool(getattr(sys, "frozen", False))}
            ),
            encoding="utf-8",
        )
        logging.info("Forma server ready: %s", server.url)
        icon = FRONTEND_DIR / "assets" / "forma.ico"
        window = create_window(server, storage, icon)
        run_window(window, storage, icon, arguments.debug)
        return 0
    except Exception:
        logging.exception("Desktop startup failed")
        show_error(
            "Не удалось запустить Forma.\n\n"
            + (
                "Проверьте наличие Microsoft Edge WebView2 Runtime.\n"
                if sys.platform == "win32"
                else "Проверьте совместимость версии macOS и архитектуры приложения.\n"
            )
            + f"Подробности: {storage / 'logs' / 'desktop.log'}"
        )
        return 1
    finally:
        if server is not None:
            server.close()
        runtime_path.unlink(missing_ok=True)
        instance.close()


if __name__ == "__main__":
    raise SystemExit(main())
