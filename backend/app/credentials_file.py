"""Nơi cất API Key khi không có Windows Credential Manager (chạy trong Docker).

Key được mã hoá rồi mới ghi vào thư mục dữ liệu. Khoá giải mã nằm ở một file riêng
(STUDIO_SECRET_FILE, trong Docker là một ổ dữ liệu khác), tự sinh ở lần lưu đầu tiên.
Kém an toàn hơn kho của Windows: ai lấy được cả hai nơi thì đọc được key.
"""
from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .credentials import CredentialError


def _write_private(path: Path, data: bytes, *, replace: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(data)
    if replace or not path.exists():
        os.replace(temporary, path)
    else:
        temporary.unlink()


class FileCredentials:
    label = "file mã hoá của Studio"

    def __init__(self, storage: Path, secret: Path):
        self.folder, self.secret = storage / "keys", secret

    def _cipher(self) -> Fernet:
        try:
            return Fernet(self.secret.read_bytes())
        except (OSError, ValueError) as exc:
            raise CredentialError(f"Không đọc được khoá giải mã ({type(exc).__name__}).") from None

    def get(self, provider_id: str) -> str | None:
        try:
            data = (self.folder / f"{provider_id}.enc").read_bytes()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise CredentialError(f"Không đọc được file key ({type(exc).__name__}).") from None
        try:
            return self._cipher().decrypt(data).decode("utf-8")
        except InvalidToken:
            raise CredentialError("Khoá giải mã không khớp với key đã lưu. Hãy nhập lại API Key.") from None

    def has(self, provider_id: str) -> bool:
        return self.get(provider_id) is not None

    def save(self, provider_id: str, key: str) -> None:
        try:
            if not self.secret.exists():
                _write_private(self.secret, Fernet.generate_key(), replace=False)
            _write_private(self.folder / f"{provider_id}.enc", self._cipher().encrypt(key.encode("utf-8")), replace=True)
        except OSError as exc:
            raise CredentialError(f"Không lưu được key ({type(exc).__name__}).") from None

    def delete(self, provider_id: str) -> bool:
        try:
            (self.folder / f"{provider_id}.enc").unlink()
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise CredentialError(f"Không xoá được key ({type(exc).__name__}).") from None
        return True
