"""Public status values and the allowed lifecycle of one job execution."""

from enum import Enum

from app.errors import ConversionError
from app.execution import Cancelled


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    DONE = "done"
    PARTIAL = "partial"
    FAILED = "failed"


ACTIVE = {JobStatus.QUEUED, JobStatus.RUNNING, JobStatus.CANCELLING}
TERMINAL = set(JobStatus) - ACTIVE
TRANSITIONS = {
    JobStatus.QUEUED: {JobStatus.RUNNING, JobStatus.CANCELLING, JobStatus.CANCELLED, JobStatus.FAILED},
    JobStatus.RUNNING: {
        JobStatus.CANCELLING,
        JobStatus.CANCELLED,
        JobStatus.DONE,
        JobStatus.PARTIAL,
        JobStatus.FAILED,
    },
    JobStatus.CANCELLING: {JobStatus.CANCELLED, JobStatus.FAILED},
}


def validate_transition(previous, requested):
    previous, requested = JobStatus(previous), JobStatus(requested)
    if previous == requested:
        return requested
    if previous == JobStatus.CANCELLING and requested in {JobStatus.DONE, JobStatus.PARTIAL}:
        # Cancellation won the race with the final publication of results.
        raise Cancelled("Задание отменено.", code="task_cancelled")
    if requested not in TRANSITIONS.get(previous, set()):
        raise ConversionError(
            f"Недопустимый переход состояния: {previous.value} → {requested.value}.",
            code="job_transition_invalid",
            parameters={"previous": previous.value, "requested": requested.value},
        )
    return requested
