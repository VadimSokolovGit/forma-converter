"""Warning metadata travels beside legacy strings, never inside their text."""


def warning_record(message, *, code=None, parameters=None, index=None, message_info=None):
    info = {"code": code, "parameters": dict(parameters or {})} if code else message_info
    record = {"message": message, "message_info": info}
    if index is not None:
        record["index"] = index
    return record


def pack_warnings(records):
    """Keep the legacy first-occurrence order and every source's metadata."""
    messages, details, positions = [], [], {}
    for record in records:
        message = record["message"]
        if message not in positions:
            positions[message] = len(messages)
            messages.append(message)
        details.append({**record, "warning_index": positions[message]})
    return messages, details
