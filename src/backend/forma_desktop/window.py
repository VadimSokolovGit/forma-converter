"""Окно pywebview, русские диалоги и корректное закрытие после конвертации."""

import ctypes
import json
import logging
import sys
import threading
import time

logger = logging.getLogger(__name__)

LOCALIZATION = {
    "global.quitConfirmation": "Закрыть Forma?",
    "global.ok": "ОК",
    "global.quit": "Выйти",
    "global.cancel": "Отмена",
    "global.saveFile": "Сохранить результат",
    "global.openFile": "Выберите файлы",
    "global.save": "Сохранить",
    "global.open": "Открыть",
    "global.allFiles": "Все файлы",
    "windows.fileFilter.allFiles": "Все файлы",
}


def show_error(message: str) -> None:
    if sys.platform == "darwin":
        from AppKit import NSAlert

        alert = NSAlert.alloc().init()
        alert.setMessageText_("Forma")
        alert.setInformativeText_(message)
        alert.runModal()
    else:
        ctypes.windll.user32.MessageBoxW(None, message, "Forma", 0x10)


def dark_titlebar(window) -> None:
    if sys.platform != "win32":
        return
    try:
        handle = window.native.Handle.ToInt64()
        enabled = ctypes.c_int(1)
        # Меняется оформление только собственного окна, не настройки Windows.
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(handle), 20, ctypes.byref(enabled), ctypes.sizeof(enabled)
        )
    except Exception:
        logger.debug("Dark titlebar is not supported", exc_info=True)


def create_window(server, storage, icon):
    import webview

    from forma_desktop.bridge import DesktopApi
    from forma_desktop.inputs import InputService
    from forma_desktop.results import ResultService

    store = server.application.state.store
    results = ResultService(store, storage)
    store.on_completed = results.on_completed
    inputs = InputService(store)
    bridge = DesktopApi(results, inputs)
    bridge._shell_storage = storage

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    window = webview.create_window(
        "Forma",
        server.url,
        js_api=bridge,
        width=1140,
        height=800,
        min_size=(760, 600),
        background_color="#111214",
        text_select=True,
        zoomable=True,
    )
    bridge._window = window

    def wire_drop():
        from webview.dom import DOMEventHandler

        def dropped(event, event_name, allow_unknown):
            if not event.get("dataTransfer", {}).get("files"):
                return  # Reordering cards is handled entirely by the frontend.
            paths = [
                item["pywebviewFullPath"]
                for item in event.get("dataTransfer", {}).get("files", [])
                if item.get("pywebviewFullPath")
            ]
            payload = (
                inputs.register(paths, allow_unknown=allow_unknown)
                if paths
                else {"files": [], "errors": ["Не удалось получить пути. Нажмите «выберите на компьютере»."]}
            )
            window.evaluate_js(
                "window.dispatchEvent(new CustomEvent("
                + json.dumps(event_name)
                + ", {detail: "
                + json.dumps(payload, ensure_ascii=True)
                + "}));"
            )

        for selector, event_name, allow_unknown in (
            ("#file-area", "forma:nativefiles", False),
            ("#compression-file-area", "forma:compressionnativefiles", True),
        ):

            def handle(event, name=event_name, unknown=allow_unknown):
                dropped(event, name, unknown)

            window.dom.get_element(selector).on("drop", DOMEventHandler(handle, prevent_default=True))

    window.events.loaded += wire_drop
    window.events.before_show += lambda: dark_titlebar(window)
    waiting = threading.Event()

    def wait_then_close():
        while server.active_jobs():
            time.sleep(0.2)
        window.destroy()

    def on_closing():
        if not server.active_jobs():
            return True
        if not waiting.is_set() and window.create_confirmation_dialog(
            "Идёт конвертация",
            "Есть незавершённые задания. Закрыть Forma после окончания обработки?",
        ):
            waiting.set()
            threading.Thread(target=wait_then_close, daemon=True, name="forma-wait-close").start()
        return False

    window.events.closing += on_closing
    return window


def run_window(window, storage, icon, debug=False):
    import webview

    webview.start(
        gui="cocoa" if sys.platform == "darwin" else "edgechromium",
        debug=debug,
        localization=LOCALIZATION,
        private_mode=True,
        storage_path=str(storage / "webview"),
        icon=str(icon),
    )
