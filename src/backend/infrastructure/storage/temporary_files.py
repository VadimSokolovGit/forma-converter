"""Owned temporary files: editor grants, active readers and persisted job references."""

import re
import threading
import time
import uuid
from collections import Counter
from contextlib import contextmanager
from pathlib import Path


class TemporaryFiles:
    def __init__(self, storage: Path, protected_paths, guard=None):
        self.root = (storage / "edited-inputs").resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.protected_paths = protected_paths
        self.lock = threading.RLock()
        self.guard = guard or threading.RLock()
        self.grants = Counter()
        self.readers = Counter()

    def owns(self, path):
        path = Path(path)
        return (
            not path.is_symlink()
            and path.parent.resolve() == self.root
            and re.fullmatch(r"[a-f0-9]{32}\.png", path.name) is not None
        )

    def create(self, content):
        # Keep the file pinned until its native grant has been registered.
        with self.lock:
            path = self.root / (uuid.uuid4().hex + ".png")
            path.write_bytes(content)
            self.readers[path] += 1
        return path

    def pin(self, path):
        path = Path(path).resolve()
        if self.owns(path):
            with self.lock:
                self.grants[path] += 1

    def unpin(self, path):
        with self.lock:
            self._drop(self.grants, Path(path).resolve())
        self.cleanup()

    @staticmethod
    def _drop(counter, path):
        if counter[path] <= 1:
            counter.pop(path, None)
        else:
            counter[path] -= 1

    @contextmanager
    def hold(self, path):
        path = Path(path).resolve()
        owned = self.owns(path)
        if owned:
            with self.lock:
                self.readers[path] += 1
        try:
            yield path
        finally:
            if owned:
                self.finish_creation(path)

    def finish_creation(self, path):
        with self.lock:
            self._drop(self.readers, Path(path).resolve())
        self.cleanup()

    def cleanup(self):
        # Never obtain the job lock while holding the temporary-file lock.
        with self.guard:
            protected = {Path(path).resolve() for path in self.protected_paths()}
            with self.lock:
                for path in self.root.glob("*.png"):
                    if (
                        self.owns(path)
                        and path not in protected
                        and not self.grants.get(path)
                        and not self.readers.get(path)
                    ):
                        try:
                            path.unlink(missing_ok=True)
                        except OSError:
                            pass  # An OS reader may still hold it; retry on periodic cleanup.

    def close(self):
        with self.lock:
            self.grants.clear()
        self.cleanup()


@contextmanager
def temporary_directory(prefix="forma-", dir=None):
    """Unified scope for worker files; crash leftovers have a recorded owner."""
    import tempfile

    from infrastructure import config

    parent = Path(dir) if dir else config.STORAGE_DIR / "temporary"
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=prefix, dir=parent) as folder:
        with workspace_lease(folder):
            yield folder


@contextmanager
def workspace_lease(folder):
    """A child worker adds its own claim, so parent death cannot unpin its data."""
    import json
    import os

    import psutil

    root = Path(folder)
    lease = root / f".forma-owner-{uuid.uuid4().hex}.json"
    lease.write_text(
        json.dumps(dict(pid=os.getpid(), started=psutil.Process().create_time())), encoding="utf-8"
    )
    try:
        yield
    finally:
        try:
            lease.unlink(missing_ok=True)
        except OSError:
            pass


def cleanup_workspaces(root, *, grace_seconds=3600):
    """Delete only old directories with our lease marker and no live owner."""
    import json
    import shutil

    import psutil

    root = Path(root)
    if not root.exists():
        return
    try:
        folders = list(root.iterdir())
    except OSError:
        return
    for folder in folders:
        try:
            if folder.is_symlink() or not folder.is_dir() or folder.resolve().parent != root.resolve():
                continue
            leases = list(folder.glob(".forma-owner-*.json"))
            age = time.time() - folder.stat().st_mtime
        except OSError:
            continue
        if not leases or age < grace_seconds:
            continue
        active = False
        for lease in leases:
            try:
                owner = json.loads(lease.read_text(encoding="utf-8"))
                active |= abs(psutil.Process(owner["pid"]).create_time() - owner["started"]) < 0.01
            except psutil.NoSuchProcess:
                pass
            except (OSError, ValueError, KeyError, TypeError, psutil.AccessDenied):
                active = True  # Uncertain ownership is not permission to delete.
        if not active:
            shutil.rmtree(folder, ignore_errors=True)
