"""Same-user launch inbox. No HTTP endpoint accepts filesystem paths."""

import json
import logging
import time
import uuid
from pathlib import Path

PROFILES = {"open", "jpeg", "pdf", "photo", "compress"}
MAX_REQUESTS = 100


def enqueue(storage, paths, profile="open"):
    if profile not in PROFILES:
        raise ValueError("Unknown shell action")
    paths = [str(Path(path).resolve()) for path in paths[:20]]
    if not paths:
        return
    folder = Path(storage) / "shell-inbox"
    folder.mkdir(parents=True, exist_ok=True)
    if len(list(folder.glob("*.json"))) >= MAX_REQUESTS:
        raise ValueError("Too many pending file requests")
    destination = folder / f"{time.time_ns()}-{uuid.uuid4().hex}.json"
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"paths": paths, "profile": profile, "created": time.time()}), encoding="utf-8"
    )
    temporary.replace(destination)


def drain(storage, inputs):
    folder = Path(storage) / "shell-inbox"
    if not folder.exists():
        return []
    requests = []
    for path in sorted(folder.glob("*.json"))[:MAX_REQUESTS]:
        try:
            if time.time() - path.stat().st_mtime < 0.6:
                continue  # Coalesce Explorer's per-file invocations.
            if path.stat().st_size > 65536:
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            paths, profile = payload["paths"], payload["profile"]
            if profile not in PROFILES or time.time() - payload["created"] > 3600:
                continue
            if (
                not isinstance(paths, list)
                or not 1 <= len(paths) <= 20
                or not all(isinstance(p, str) for p in paths)
            ):
                continue
            group = next(
                (r for r in requests if r["profile"] == profile and len(r["paths"]) + len(paths) <= 20), None
            )
            if group is None:
                group = {"paths": [], "profile": profile}
                requests.append(group)
            group["paths"].extend(paths)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        finally:
            # Young requests must remain for the next poll.
            if path.exists() and time.time() - path.stat().st_mtime >= 0.6:
                path.unlink(missing_ok=True)
    result = [
        dict(inputs.register(list(dict.fromkeys(r["paths"])), allow_unknown=True), profile=r["profile"])
        if r["profile"] == "compress"
        else dict(inputs.register(list(dict.fromkeys(r["paths"]))), profile=r["profile"])
        for r in requests
    ]
    for request in result:
        logging.getLogger(__name__).info(
            "Shell action %s: %s files", request["profile"], len(request["files"])
        )
    return result
