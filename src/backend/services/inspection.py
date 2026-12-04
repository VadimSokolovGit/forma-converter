"""Content inspection over one injected format/workbook adapter."""

from services.ports import FileInspector


class InspectionService:
    def __init__(self, inspector: FileInspector):
        self.inspector = inspector

    @property
    def supported_inputs(self):
        return self.inspector.supported_inputs

    def detect_extension(self, source):
        return self.inspector.detect_extension(source)

    def source_extension(self, path):
        return self.inspector.source_extension(path)

    def sheet_names(self, source):
        return self.inspector.sheet_names(source)

    def database_tables(self, source, table=None):
        return self.inspector.database_tables(source, table)
