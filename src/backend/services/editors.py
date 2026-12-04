"""Shared image/scan scenarios over decoder and isolated scan ports."""

from domain.scan_inputs import parse_data_url, validate_scan_content

from services.ports import ImageSource, ScanProcessor


class EditorService:
    def __init__(self, images: ImageSource, scans: ScanProcessor, *, max_file_bytes: int):
        self.images, self.scans = images, scans
        self.max_file_bytes = max_file_bytes

    def source(self, content, extension):
        return self.images.source(content, extension)

    def process_scan(self, content, settings):
        validate_scan_content(content, max_file_bytes=self.max_file_bytes)
        return self.scans.process(content, settings)

    def scan_from_data_url(self, data, settings):
        content, settings = parse_data_url(data, settings, max_file_bytes=self.max_file_bytes)
        return self.process_scan(content, settings)
