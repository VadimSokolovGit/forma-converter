"""Запуск CLI с таймаутом, отменой и остановкой собственного дерева процессов."""

import logging
import os
import signal
import subprocess
import sys
import time

from domain.errors import ConversionError

from infrastructure.config import BACKEND_DIR, PROCESS_TIMEOUT_SECONDS
from infrastructure.processes.execution import check_cancelled
from infrastructure.processes.process_tree import WindowsProcessTree

logger = logging.getLogger(__name__)


def _stop(process, tree, isolated):
    if tree:
        tree.close()
    if process.poll() is None:
        if sys.platform == "win32" and isolated:
            executable = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
            subprocess.run(
                [executable, "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        elif isolated:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            process.kill()
    process.communicate()


def run(
    arguments: list[str], timeout: int = PROCESS_TIMEOUT_SECONDS, *, check=True, isolated=False, on_poll=None
):
    check_cancelled()
    tree = None
    try:
        process = subprocess.Popen(
            arguments,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=BACKEND_DIR,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            start_new_session=isolated and sys.platform != "win32",
        )
    except OSError as exc:
        raise ConversionError(
            "Не удалось запустить движок конвертации. Проверьте его установку.", code="engine_start_failed"
        ) from exc
    if isolated and sys.platform == "win32":
        try:
            tree = WindowsProcessTree(process.pid)
        except OSError:
            logger.warning("Job Object unavailable; taskkill will stop the worker", exc_info=True)
    deadline = time.monotonic() + timeout
    try:
        while True:
            check_cancelled()
            if on_poll:
                on_poll()
            if time.monotonic() > deadline:
                raise ConversionError(
                    f"Превышено допустимое время обработки ({timeout / 60:g} мин). "
                    "Попробуйте менее затратные настройки или файл меньшего размера.",
                    code="engine_process_timeout",
                    parameters={"minutes": f"{timeout / 60:g}"},
                )
            try:
                stdout, stderr = process.communicate(timeout=0.15)
                break
            except subprocess.TimeoutExpired:
                continue
        check_cancelled()
        result = subprocess.CompletedProcess(arguments, process.returncode, stdout, stderr)
    except BaseException:
        _stop(process, tree, isolated)
        raise
    finally:
        if tree:
            tree.close()
    if check and result.returncode:
        detail = result.stderr.decode(errors="replace")[-3000:]
        logger.warning("Converter failed: %s", detail)
        if "matches no streams" in detail and "0:a" in detail:
            raise ConversionError(
                "В файле нет звуковой дорожки. Выберите видеоформат или файл со звуком.",
                code="media_audio_missing",
            )
        if "Invalid data found" in detail:
            raise ConversionError(
                "Не удалось прочитать медиаданные. Файл повреждён или имеет неверное расширение.",
                code="media_read_failed",
            )
        raise ConversionError(
            "Движок не смог обработать файл. Проверьте файл и выбранный формат.", code="engine_process_failed"
        )
    return result
