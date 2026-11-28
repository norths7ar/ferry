"""Windows file locking and local-session shutdown events (no network control API)."""

import ctypes
import msvcrt
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
_kernel.CreateEventW.restype = wintypes.HANDLE
_kernel.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_kernel.OpenEventW.restype = wintypes.HANDLE
_kernel.SetEvent.argtypes = [wintypes.HANDLE]
_kernel.SetEvent.restype = wintypes.BOOL
_kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_kernel.WaitForSingleObject.restype = wintypes.DWORD
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel.CloseHandle.restype = wintypes.BOOL


class LockBusy(Exception):
    """A lifecycle operation is already in progress."""


@contextmanager
def operation_lock(path: Path, *, probe: bool = False) -> Iterator[None]:
    with path.open("r+b" if probe else "a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in (11, 13, 36):
                raise LockBusy from None
            raise
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


class ShutdownEvent:
    """Default Windows token DACL protects the event; its name is per launch."""

    def __init__(self, name: str) -> None:
        self._handle = _kernel.CreateEventW(None, True, False, name)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())

    def requested(self) -> bool:
        result = _kernel.WaitForSingleObject(self._handle, 0)
        if result == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.get_last_error())
        return result == 0

    def close(self) -> None:
        if self._handle:
            _kernel.CloseHandle(self._handle)
            self._handle = None


def request_shutdown(name: str) -> None:
    handle = _kernel.OpenEventW(0x0002, False, name)  # EVENT_MODIFY_STATE
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not _kernel.SetEvent(handle):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        _kernel.CloseHandle(handle)
