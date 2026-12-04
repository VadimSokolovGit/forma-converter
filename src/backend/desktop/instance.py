"""Одна копия приложения для одной папки данных пользователя."""

import ctypes
import hashlib
import sys
from ctypes import wintypes
from pathlib import Path


class SingleInstance:
    def __init__(self, storage: Path):
        self.handle = None
        self.primary = True
        self.lock_file = None
        if sys.platform == "darwin":
            import fcntl

            storage.mkdir(parents=True, exist_ok=True)
            self.lock_file = (storage / "desktop.lock").open("a+")
            try:
                fcntl.flock(self.lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.primary = False
            return
        if sys.platform != "win32":
            return
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.CreateMutexW.restype = wintypes.HANDLE
        self.kernel = kernel
        digest = hashlib.sha256(str(storage.resolve()).casefold().encode()).hexdigest()[:16]
        self.handle = kernel.CreateMutexW(None, False, f"Local\\FormaDesktop-{digest}")
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.primary = ctypes.get_last_error() != 183

    def focus_existing(self) -> None:
        if sys.platform == "darwin":
            from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication

            for application in NSRunningApplication.runningApplicationsWithBundleIdentifier_(
                "local.forma.converter"
            ):
                application.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
            return
        if sys.platform != "win32":
            return
        user = ctypes.WinDLL("user32", use_last_error=True)
        user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user.FindWindowW.restype = wintypes.HWND
        handle = user.FindWindowW(None, "Forma")
        if handle:
            user.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
            user.SetForegroundWindow.argtypes = [wintypes.HWND]
            user.ShowWindowAsync(handle, 9)
            user.SetForegroundWindow(handle)

    def close(self) -> None:
        if self.lock_file:
            self.lock_file.close()
            self.lock_file = None
        if self.handle:
            self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            self.kernel.CloseHandle(self.handle)
            self.handle = None
