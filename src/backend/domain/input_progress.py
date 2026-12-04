"""Per-input final state projection with an explicit clock value."""

from domain.models import InputProgress


def finish_inputs(job, status=None, failures=None, outputs=None, *, now):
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
            item.finished_at = job.finished_at or now
        result.append(item)
    return result


