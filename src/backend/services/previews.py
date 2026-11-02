"""Preview scenario over one shared bounded renderer/cache implementation."""

from services.ports import PreviewRenderer


class PreviewService:
    def __init__(self, renderer: PreviewRenderer):
        self.renderer = renderer

    def create(self, content, extension, page=None, zoom=1):
        return self.renderer.create(content, extension, page, zoom)

    def from_path(self, path, page=None, zoom=1):
        return self.renderer.from_path(path, page, zoom)
