"""Progress updates and throttling over repository and clock ports."""

import math

from domain.models import InputProgress

from services.ports import Clock


class InputTracker:
    def __init__(self, store, identifier, *, clock: Clock):
        self.clock = clock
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
            item.started_at = value.get("started_at") or item.started_at or self.clock.time()
            if item.status in ("converted", "failed"):
                item.finished_at = value.get("finished_at") or self.clock.time()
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
            now = self.clock.monotonic()
            # State changes persist immediately. Smooth updates do not rewrite the manifest on every poll.
            if item.status != previous_status or now - self.saved.get(index, 0) >= 0.5:
                self.saved[index] = now
                self.store.update(self.identifier, input_progress=job.input_progress, **changes)
