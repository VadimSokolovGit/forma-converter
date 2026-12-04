"""Узкий JS-мост: папку выбирает Windows, файлы открываются только по ID результата."""

import logging
import os
import subprocess
import sys
from pathlib import Path

from domain.errors import ConversionError
from pydantic import ValidationError

from desktop.results import ResultError

logger = logging.getLogger(__name__)


def open_file(path: Path):
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", str(path.resolve())])
    else:
        os.startfile(path)


def reveal_file(path: Path):
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", "-R", str(path.resolve())])
    else:
        subprocess.Popen(["explorer.exe", "/select,", str(path)])


class DesktopApi:
    def __init__(self, service, inputs=None):
        self._service = service
        self._window = None
        self._inputs = inputs

    def _call(self, operation, *arguments):
        try:
            return {"ok": True, "value": operation(*arguments)}
        except (OSError, ResultError, ConversionError, ValidationError) as exc:
            logger.warning("Desktop action failed: %s", exc)
            message = (
                str(exc)
                if isinstance(exc, (ResultError, ConversionError))
                else "Проверьте файл и выбранные параметры."
            )
            result = {"ok": False, "error": message}
            info = getattr(exc, "error_info", None)
            if info is None and isinstance(exc, (OSError, ValidationError)):
                info = {"code": "native_check_parameters", "parameters": {}}
            if info is not None:
                result["error_info"] = info
            return result

    def settings(self):
        return self._call(self._service.settings)

    def take_open_requests(self):
        from desktop.shell_intake import drain

        return self._call(drain, self._shell_storage, self._inputs)

    def choose_files(self, archive_tool=False):
        import webview

        def choose():
            paths = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True)
            return self._inputs.register(list(paths or []), allow_unknown=bool(archive_tool))

        return self._call(choose)

    def release_inputs(self, identifiers):
        return self._call(self._inputs.release, identifiers)

    def preview_input(self, identifier, page=None, zoom=1):
        return self._call(self._inputs.preview, identifier, page, zoom)

    def input_sheets(self, identifier):
        return self._call(self._inputs.sheets, identifier)

    def database_tables(self, identifier, table=None):
        return self._call(self._inputs.database_tables, identifier, table)

    def archive_contents(self, identifier):
        return self._call(self._inputs.archive_contents, identifier)

    def process_scan(self, image, settings):
        if self._inputs is None:
            from bootstrap import build_features

            editors = build_features().editors
        else:
            editors = self._inputs.features.editors
        return self._call(editors.scan_from_data_url, image, settings)

    def editor_source(self, identifier):
        return self._call(self._inputs.editor_source, identifier)

    def editor_save(self, identifier, image):
        return self._call(self._inputs.editor_save, identifier, image)

    def convert_local(self, identifiers, target, options):
        return self._call(self._inputs.convert, identifiers, target, options)

    def choose_folder(self):
        import webview

        def choose():
            current = Path(self._service.settings()["folder"])
            while not current.is_dir() and current.parent != current:
                current = current.parent
            folders = self._window.create_file_dialog(
                webview.FileDialog.FOLDER,
                directory=str(current),
            )
            return self._service.choose_folder(Path(folders[0])) if folders else self._service.settings()

        return self._call(choose)

    def set_auto_save(self, enabled):
        return self._call(self._service.set_auto_save, enabled)

    def saved_jobs(self, identifiers):
        return self._call(self._service.saved_jobs, identifiers)

    def save_job(self, identifier):
        return self._call(self._service.save_job, identifier)

    def save_file(self, identifier, file_id):
        return self._call(self._service.save_job, identifier, file_id)

    def open_file(self, identifier, file_id):
        return self._call(lambda: open_file(self._service.saved_file(identifier, file_id)))

    def show_file(self, identifier, file_id):
        return self._call(lambda: reveal_file(self._service.saved_file(identifier, file_id)))

    def open_results_folder(self):
        def open_folder():
            folder = Path(self._service.settings()["folder"])
            folder.mkdir(parents=True, exist_ok=True)
            open_file(folder)

        return self._call(open_folder)
