"""Общий для заданий бюджет процессов и оценка памяти одного конвертера."""

import os
import threading
from contextlib import contextmanager

import psutil
from domain.formats import RAWS, engine_for
from PIL import Image

from infrastructure.processes.execution import check_cancelled

MIB = 1024 * 1024


def requirements(source, target):
    if source.suffix[1:].lower() in (*RAWS, "svg"):
        return 1024 * MIB, True
    engine = engine_for(source.suffix[1:], target)
    heavy = engine not in ("images", "data")
    memory = 512 * MIB
    if engine == "images":
        try:
            with Image.open(source) as image:
                # Декодирование, копии кадров и цветовые преобразования.
                pixels = min(80_000_000, image.width * image.height * getattr(image, "n_frames", 1))
                memory = 128 * MIB + pixels * 24
        except (OSError, ValueError):
            memory, heavy = 1024 * MIB, True  # SVG/RAW и неизвестный заголовок.
    elif engine == "data":
        memory = min(1024 * MIB, 192 * MIB + source.stat().st_size * 30)
    elif engine in ("ocr", "pdf", "ebooks", "markup"):
        memory = 1024 * MIB
    return memory, heavy


class ResourceBudget:
    def __init__(self, slots=None, memory=None):
        self.slots = slots or max(1, min(4, (os.cpu_count() or 2) // 2))
        self.memory = memory or max(256 * MIB, min(4096 * MIB, int(psutil.virtual_memory().available * .45)))
        self.condition = threading.Condition()
        self.active = self.used = self.heavy = 0

    @contextmanager
    def reserve(self, memory, heavy):
        memory = min(memory, self.memory)
        with self.condition:
            while self.active >= self.slots or self.used + memory > self.memory or (heavy and self.heavy):
                check_cancelled()
                self.condition.wait(.1)
            check_cancelled()
            self.active += 1
            self.used += memory
            self.heavy += int(heavy)
        try:
            yield
        finally:
            with self.condition:
                self.active -= 1
                self.used -= memory
                self.heavy -= int(heavy)
                self.condition.notify_all()
