"""Per-input lifecycle, including rollback on cancellation and failed publication."""

import math
import time

from app.models import InputProgress


def finish_inputs(job, status=None, failures=None, outputs=None):
    status = status or job.status
    failed = {item.index: item for item in (job.failures if failures is None else failures)}
    outputs = job.outputs if outputs is None else outputs
    records = {item.index: item for item in job.input_progress}
    result = []
    for index in range(len(job.names)):
        item = records.get(index, InputProgress(index=index)).model_copy(deep=True)
        item.eta_seconds = None
        if status in ("done", "partial"):
            item.status = "failed" if index in failed else "done"
            item.progress = 100
            item.message = failed[index].message if index in failed else "Готов"
            item.message_info = failed[index].message_info if index in failed else {
                "code": "input_done", "parameters": {}}
            sizes = [output.size for output in outputs if output.source_index == index]
            item.output_size = sum(sizes) if sizes else None
        elif status in ("failed", "cancelled"):
            if index in failed or item.status == "failed":
                item.status = "failed"
                if index in failed:
                    item.message = failed[index].message
                    item.message_info = failed[index].message_info
            elif item.started_at is None:
                item.status = "cancelled" if status == "cancelled" else "skipped"
                item.message = (
                    "Задание отменено" if status == "cancelled" else "Не обработан из-за ошибки задания"
                )
                item.message_info = {"code": "input_cancelled" if status == "cancelled"
                                     else "input_skipped", "parameters": {}}
            else:
                item.status = "cancelled" if status == "cancelled" else "failed"
                item.message = (
                    "Задание отменено; результат не сохранён"
                    if status == "cancelled"
                    else (job.error or "Результат задания не сохранён")
                )
                item.message_info = ({"code": "input_cancelled_unsaved", "parameters": {}}
                                     if status == "cancelled" else job.error_info if job.error
                                     else {"code": "input_unsaved", "parameters": {}})
            item.output_size = None
        if item.started_at is not None and item.finished_at is None:
            item.finished_at = job.finished_at or time.time()
        result.append(item)
    return result


class InputTracker:
    def __init__(self, store, identifier):
        self.store, self.identifier = store, identifier
        self.saved = {}

    def record(self, value, **changes):
        with self.store.lock:
            job = self.store.jobs[self.identifier]
            index = value.get("index", 0)
            records = {item.index: item for item in job.input_progress}
            if not 0 <= index < len(job.names):
                return
            item = records.get(index, InputProgress(index=index))
            previous_status = item.status
            item.status = value.get("state", "running")
            if item.status not in ("running", "converted", "failed"):
                item.status = "running"
            fraction = value.get("fraction")
            item.progress = round(max(0, min(1, fraction)) * 100) if fraction is not None else None
            item.message = value.get("detail", "Обрабатывается")
            item.message_info = value.get("message_info") or value.get("failure", {}).get("message_info")
            item.started_at = value.get("started_at") or item.started_at or time.time()
            if item.status in ("converted", "failed"):
                item.finished_at = value.get("finished_at") or time.time()
            for field in ("media_elapsed", "media_duration", "eta_seconds"):
                value_number = value.get(field)
                setattr(
                    item,
                    field,
                    value_number
                    if isinstance(value_number, (int, float))
                    and math.isfinite(value_number)
                    and value_number >= 0
                    else None,
                )
            if value.get("output_size") is not None:
                item.output_size = max(0, int(value["output_size"]))
            records[index] = item
            job.input_progress = [records.get(i, InputProgress(index=i)) for i in range(len(job.names))]
            now = time.monotonic()
            # State changes persist immediately. Smooth updates do not rewrite the manifest on every poll.
            if item.status != previous_status or now - self.saved.get(index, 0) >= 0.5:
                self.saved[index] = now
                self.store.update(self.identifier, input_progress=job.input_progress, **changes)
