"""State and retention decisions; filesystem actions belong to repository adapters."""

from domain.errors import ConversionError
from domain.job_status import ACTIVE, TERMINAL, JobStatus


def recover_interrupted(job, *, now):
    if job.status not in ACTIVE:
        return job
    restored = job.model_copy(deep=True)
    restored.status = JobStatus.FAILED
    restored.error = "Приложение было закрыто во время обработки."
    restored.error_info = {"code": "job_interrupted", "parameters": {}}
    restored.message_info = None
    restored.error_action = "Нажмите «Повторить», если исходники ещё доступны, или загрузите файлы заново."
    restored.error_action_info = {"code": "advice_interrupted", "parameters": {}}
    restored.finished_at = now
    restored.phase = "failed"
    restored.outputs = []
    return restored


def expired(job, *, now, ttl):
    return job.status in TERMINAL and now - (job.finished_at or job.created_at) > ttl


def require_deletable(job):
    if job.status in ACTIVE:
        raise ConversionError("Дождитесь завершения задания перед удалением.", code="delete_wait_job")


def require_downloadable(job):
    if job is None or job.status not in (JobStatus.DONE, JobStatus.PARTIAL):
        raise ConversionError("Результат ещё не готов или уже удалён.", code="download_unavailable")
