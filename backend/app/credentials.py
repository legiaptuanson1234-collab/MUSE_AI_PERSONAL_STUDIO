"""Nơi cất API Key: Windows Credential Manager.

Windows mã hoá dữ liệu này theo tài khoản đăng nhập. Key chỉ được đọc ra ngay lúc gọi API,
không nằm trong mã nguồn, SQLite, log, file cấu hình hay bất kỳ phản hồi HTTP nào của Studio.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import re
import sys
from ctypes import wintypes
from pathlib import Path

from . import config

GENERIC = 1
PERSIST_LOCAL_MACHINE = 2  # ở lại máy này, không đồng bộ sang máy khác
NOT_FOUND = 1168
KEY = re.compile(r"[\x21-\x7e]{12,512}")  # không khoảng trắng, không ký tự điều khiển


class CredentialError(RuntimeError):
    pass


class _Credential(ctypes.Structure):
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_char)), ("Persist", wintypes.DWORD),
                ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR)]


if sys.platform == "win32":
    _api = ctypes.WinDLL("advapi32", use_last_error=True)
    _api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_Credential))]
    _api.CredWriteW.argtypes = [ctypes.POINTER(_Credential), wintypes.DWORD]
    _api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    _api.CredFree.argtypes = [ctypes.c_void_p]
    _api.CredFree.restype = None


class WindowsCredentials:
    label = "Windows Credential Manager"

    def __init__(self, storage: Path):
        # Bộ kiểm thử và Studio phụ dùng thư mục lưu trữ khác nên không đụng tới key thật.
        same = storage.resolve() == (config.ROOT / "storage").resolve()
        self._scope = "" if same else "/" + hashlib.sha256(str(storage.resolve()).encode()).hexdigest()[:12]

    def _target(self, provider_id: str) -> str:
        return f"MuseAIPersonalStudio/{provider_id}{self._scope}"

    def get(self, provider_id: str) -> str | None:
        found = ctypes.POINTER(_Credential)()
        if not _api.CredReadW(self._target(provider_id), GENERIC, 0, ctypes.byref(found)):
            code = ctypes.get_last_error()
            if code == NOT_FOUND:
                return None
            raise CredentialError(f"Windows Credential Manager không đọc được (mã {code}).")
        try:
            item = found.contents
            return ctypes.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("utf-8")
        finally:
            _api.CredFree(found)

    def has(self, provider_id: str) -> bool:
        return self.get(provider_id) is not None

    def save(self, provider_id: str, key: str) -> None:
        data = key.encode("utf-8")
        blob = ctypes.create_string_buffer(data, len(data))
        item = _Credential(Type=GENERIC, TargetName=self._target(provider_id), UserName="API Key", Persist=PERSIST_LOCAL_MACHINE,
                           CredentialBlobSize=len(data), CredentialBlob=ctypes.cast(blob, ctypes.POINTER(ctypes.c_char)))
        if not _api.CredWriteW(ctypes.byref(item), 0):
            raise CredentialError(f"Windows Credential Manager không lưu được (mã {ctypes.get_last_error()}).")

    def delete(self, provider_id: str) -> bool:
        if _api.CredDeleteW(self._target(provider_id), GENERIC, 0):
            return True
        code = ctypes.get_last_error()
        if code == NOT_FOUND:
            return False
        raise CredentialError(f"Windows Credential Manager không xoá được (mã {code}).")


def default_store(storage: Path):
    """Kho của Windows; nơi khác (Docker) thì file mã hoá."""
    if sys.platform == "win32":
        return WindowsCredentials(storage)
    from .credentials_file import FileCredentials  # cần gói cryptography, chỉ có trong ảnh Docker
    return FileCredentials(storage, Path(os.environ.get("STUDIO_SECRET_FILE") or storage.parent / "secret" / "master.key"))


def valid(key: str) -> bool:
    return KEY.fullmatch(key) is not None


def fingerprint(key: str) -> str:
    """Mã nhận dạng ngắn để biết một tác vụ đã dùng đúng key này hay không. Không suy ngược ra key được."""
    return hashlib.sha256(b"muse-studio-key-id\0" + key.encode()).hexdigest()[:16]
