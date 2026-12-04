"""System IO, clock and identifiers used by application-service ports."""

import json
import shutil
import time
import uuid


class SystemClock:
    def time(self):
        return time.time()

    def monotonic(self):
        return time.monotonic()


class FileSystem:
    def size(self, path):
        return path.stat().st_size

    def is_file(self, path):
        return path.is_file()

    def mkdir(self, path):
        path.mkdir()

    def move(self, source, destination):
        source.replace(destination)

    def copy(self, source, destination):
        shutil.copyfile(source, destination)

    def remove_tree(self, path, *, ignore_errors=False):
        shutil.rmtree(path, ignore_errors=ignore_errors)

    def unlink(self, path, *, missing_ok=False):
        path.unlink(missing_ok=missing_ok)

    def glob(self, root, pattern):
        return list(root.glob(pattern))

    def write_json(self, path, records):
        path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")


def new_id():
    return uuid.uuid4().hex
