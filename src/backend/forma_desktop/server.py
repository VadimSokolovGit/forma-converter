"""Собственный сервер окна на свободном loopback-порту."""

import logging
import socket
import threading
import time

import uvicorn

logger = logging.getLogger(__name__)


class LocalServer:
    def __init__(self, application):
        self.application = application
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self.socket.bind(("127.0.0.1", 0))
        self.socket.listen(128)
        self.port = self.socket.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.server = uvicorn.Server(
            uvicorn.Config(
                application,
                host="127.0.0.1",
                port=self.port,
                log_config=None,
                access_log=False,
                ws="none",
                timeout_graceful_shutdown=15,
            )
        )
        self.error: BaseException | None = None
        self.thread = threading.Thread(target=self._run, name="forma-local-server", daemon=True)

    def _run(self):
        try:
            self.server.run(sockets=[self.socket])
        except BaseException as exc:
            self.error = exc
            logger.exception("Local server stopped unexpectedly")

    def start(self, timeout: float = 30) -> None:
        self.thread.start()
        deadline = time.monotonic() + timeout
        while not self.server.started:
            if self.error or not self.thread.is_alive():
                raise RuntimeError("Не удалось запустить локальный сервер Forma.") from self.error
            if time.monotonic() > deadline:
                self.close()
                raise RuntimeError("Локальный сервер Forma не запустился за 30 секунд.")
            time.sleep(0.05)

    def active_jobs(self) -> bool:
        store = getattr(self.application.state, "store", None)
        if store is None:
            return False
        with store.lock:
            return any(job.status in ("queued", "running", "cancelling") for job in store.jobs.values())

    def close(self) -> None:
        self.server.should_exit = True
        if self.thread.is_alive():
            self.thread.join(timeout=20)
        self.socket.close()
