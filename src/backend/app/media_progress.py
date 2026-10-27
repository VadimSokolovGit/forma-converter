"""Conservative per-attempt ETA. Repeated heartbeats never create a speed estimate."""

import math
import statistics
import time
from collections import deque


class MediaEstimate:
    def __init__(self):
        self.started = time.monotonic()
        self.samples = deque(maxlen=6)
        self.previous = 0.0
        self.changed_at = self.started
        self.last_eta = None

    def observe(self, processed, duration):
        now = time.monotonic()
        if not math.isfinite(processed) or processed < 0:
            return None
        if processed < self.previous:
            self.started = now
            self.samples.clear()
            self.last_eta = None
        changed = processed > self.previous
        self.previous = processed
        if not changed:
            return self.last_eta if now - self.changed_at <= 2 else None
        self.changed_at = now
        if not self.samples or now - self.samples[-1][0] >= 1:
            self.samples.append((now, processed))
        if (
            not duration
            or not math.isfinite(duration)
            or duration <= 0
            or now - self.started < 8
            or not 0.03 <= processed / duration < 0.97
            or len(self.samples) < 5
            or self.samples[-1][0] - self.samples[0][0] < 4
        ):
            self.last_eta = None
            return None
        rates = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(self.samples, list(self.samples)[1:])]
        if min(rates) <= 0 or statistics.pstdev(rates) / statistics.mean(rates) > 0.20:
            self.last_eta = None
            return None
        self.last_eta = max(0, (duration - processed) / statistics.median(rates))
        return self.last_eta
