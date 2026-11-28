"""Current-user Windows DPAPI protection; no plaintext fallback."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes


class CredentialProtectionError(RuntimeError):
    """A credential could not be protected or recovered for this Windows user."""


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


class WindowsCredentialProtector:
    """DPAPI user scope, with UI disabled for unattended service operation."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise CredentialProtectionError("Credential protection requires Windows DPAPI")
        self._crypt = ctypes.WinDLL("crypt32", use_last_error=True)
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._crypt.CryptProtectData.argtypes = [
            ctypes.POINTER(_Blob),
            wintypes.LPCWSTR,
            ctypes.POINTER(_Blob),
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(_Blob),
        ]
        self._crypt.CryptProtectData.restype = wintypes.BOOL
        self._crypt.CryptUnprotectData.argtypes = [
            ctypes.POINTER(_Blob),
            ctypes.c_void_p,
            ctypes.POINTER(_Blob),
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(_Blob),
        ]
        self._crypt.CryptUnprotectData.restype = wintypes.BOOL
        self._kernel.LocalFree.argtypes = [ctypes.c_void_p]
        self._kernel.LocalFree.restype = ctypes.c_void_p

    def protect(self, plaintext: bytes) -> bytes:
        return self._transform(plaintext, encrypt=True)

    def unprotect(self, ciphertext: bytes) -> bytes:
        return self._transform(ciphertext, encrypt=False)

    def _transform(self, value: bytes, *, encrypt: bool) -> bytes:
        buffer = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
        source = _Blob(len(value), buffer)
        output = _Blob()
        operation = self._crypt.CryptProtectData if encrypt else self._crypt.CryptUnprotectData
        if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
            code = ctypes.get_last_error()
            raise CredentialProtectionError(f"Windows credential protection failed ({code})")
        try:
            return ctypes.string_at(output.data, output.size)
        finally:
            if output.data:
                ctypes.memset(output.data, 0, output.size)
                self._kernel.LocalFree(output.data)
