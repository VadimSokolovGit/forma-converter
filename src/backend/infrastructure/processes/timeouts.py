"""Absolute safety limits and a separate watchdog for stalled operations."""

import time

from domain.errors import ConversionError
from domain.formats import engine_for

from infrastructure.config import PROCESS_TIMEOUT_SECONDS
from infrastructure.files.inspection import source_extension

MEDIA_TIMEOUT = 6 * 60 * 60
DOCUMENT_TIMEOUT = 2 * 60 * 60


def operation_timeout(source, target):
    engine = engine_for(source_extension(source), target)
    if engine == "media":
        return MEDIA_TIMEOUT
    if engine in ("pdf", "pdf_word", "ocr", "document", "spreadsheet", "presentation", "ebooks"):
        return DOCUMENT_TIMEOUT
    return PROCESS_TIMEOUT_SECONDS


class ProgressWatchdog:
    def __init__(self, idle=PROCESS_TIMEOUT_SECONDS):
        self.idle = idle
        self.index = None
        self.fraction = -1
        self.changed = time.monotonic()

    def observe(self, index, fraction):
        # A fallback/stage restart can reset a real progress counter to zero.
        # An unchanged value (even with new heartbeat text) cannot keep a stalled worker alive.
        if index != self.index or fraction is not None and fraction != self.fraction:
            self.changed = time.monotonic()
            self.fraction = fraction if fraction is not None else -1
            self.index = index

    def check(self):
        if time.monotonic() - self.changed > self.idle:
            raise ConversionError(
                "Нет продвижения обработки в течение 10 минут. Проверьте файл или отмените задание.",
                code="progress_stalled",
            )
