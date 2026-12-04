"""Archive-inspection scenario independent of archive libraries and source transport."""

from services.ports import ArchiveReader


class ArchiveService:
    def __init__(self, reader: ArchiveReader):
        self.reader = reader

    def inspect(self, source, extension, single_name):
        return self.reader.inspect(source, extension, single_name)
