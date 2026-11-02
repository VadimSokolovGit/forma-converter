import io
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image

from app.converters import worker
from app.errors import ConversionError
from app.execution import Cancelled, check_cancelled, task_context
from app.models import Options
from app.resources import MIB, ResourceBudget, requirements
from tests.fixtures.jobs import result_bytes, submit


def test_twenty_files_use_two_real_processes_and_keep_order(client, monkeypatch):
    monkeypatch.setattr(worker, "_budget", ResourceBudget(slots=2, memory=512 * MIB))
    monkeypatch.setattr(worker, "MIN_PARALLEL_BYTES", 1)
    original = worker.run
    lock = threading.Lock()
    active, peak, calls = 0, 0, 0

    def observe(*args, **kwargs):
        nonlocal active, peak, calls
        with lock:
            active += 1
            calls += 1
            peak = max(peak, active)
        try:
            time.sleep(.1)
            return original(*args, **kwargs)
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(worker, "run", observe)
    files = []
    for index in range(20):
        content = io.BytesIO()
        Image.new("RGB", (96, 64), (index * 10, 80, 100)).save(content, "PNG")
        files.append((f"Фото {index}.png", content.getvalue()))
    job = submit(client, files, "bmp")
    assert job["status"] == "done", job
    assert calls == peak == 2
    assert [item["name"] for item in job["outputs"]] == [f"Фото {index}.bmp" for index in range(20)]
    for index in range(20):
        with Image.open(io.BytesIO(result_bytes(client, job, index))) as image:
            assert image.getpixel((0, 0)) == (index * 10, 80, 100)


@pytest.mark.parametrize("heavy,memory", [(True, 100), (False, 600)])
def test_shared_budget_limits_heavy_work_and_memory(heavy, memory):
    budget = ResourceBudget(slots=4, memory=1024 * MIB)
    active, peak = 0, 0
    barrier = threading.Barrier(3)
    lock = threading.Lock()

    def execute():
        nonlocal active, peak
        barrier.wait()
        with budget.reserve(memory * MIB, heavy):
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(.08)
            with lock:
                active -= 1

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(execute) for _ in range(2)]
        barrier.wait()
        for future in futures:
            future.result()
    assert peak == 1
    assert budget.active == budget.used == budget.heavy == 0


def test_waiting_for_memory_is_cancellable():
    budget = ResourceBudget(slots=1, memory=256 * MIB)
    event = threading.Event()

    def waiting():
        with task_context(event), budget.reserve(256 * MIB, False):
            pytest.fail("Cancelled waiter must not acquire resources")

    with ThreadPoolExecutor(max_workers=1) as pool:
        with budget.reserve(256 * MIB, False):
            future = pool.submit(waiting)
            event.set()
            with pytest.raises(Cancelled):
                future.result(timeout=2)
    assert budget.active == budget.used == 0


def test_raw_remains_heavy_even_when_pillow_recognizes_its_container(tmp_path):
    path = tmp_path / "camera.dng"
    Image.new("RGB", (100, 80)).save(path, "TIFF")
    memory, heavy = requirements(path, "jpg")
    assert heavy and memory >= 1024 * MIB


def test_one_failed_lane_cancels_siblings_and_releases_resources(tmp_path, monkeypatch):
    budget = ResourceBudget(slots=2, memory=1024 * MIB)
    monkeypatch.setattr(worker, "_budget", budget)
    monkeypatch.setattr(worker, "MIN_PARALLEL_BYTES", 1)
    items = []
    for index in range(4):
        path = tmp_path / f"{index}.png"
        Image.new("RGB", (10, 10)).save(path)
        items.append((path, tmp_path / str(index) / "out.jpg"))
    started = threading.Barrier(2)
    stopped = threading.Event()

    def fake_group(group, *args):
        started.wait(timeout=3)
        if group[0][0].stem == "0":
            raise ConversionError("Engine failed")
        try:
            while True:
                check_cancelled()
                time.sleep(.01)
        finally:
            stopped.set()

    monkeypatch.setattr(worker, "_convert_group", fake_group)
    with pytest.raises(ConversionError, match="Engine failed"):
        worker.convert_many(items, "jpg", Options(), lambda value: None)
    assert stopped.is_set()
    assert budget.active == budget.used == 0
