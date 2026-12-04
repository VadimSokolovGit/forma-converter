"""Per-input lifecycle, including rollback on cancellation and failed publication."""

import time

from bootstrap import InputTracker as InputTracker
from domain.input_progress import finish_inputs as domain_finish_inputs


def finish_inputs(job, status=None, failures=None, outputs=None):
    return domain_finish_inputs(job, status, failures, outputs, now=time.time())
