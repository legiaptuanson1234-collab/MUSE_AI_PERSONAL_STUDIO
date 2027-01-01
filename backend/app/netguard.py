"""Chặn kết nối ra ngoài máy ở mức tiến trình.

Lớp phòng vệ thứ hai, sau khoá provider: nếu có đoạn mã nào lỡ mở kết nối tới máy khác thì
Python báo lỗi ngay thay vì gửi đi. Đường ra duy nhất là connect() bên dưới. Nó chỉ mở cho
luồng đang gọi, tới đúng một máy, trong đúng lúc đang nối.
"""
from __future__ import annotations

import ipaddress
import os
import socket
import sys
import threading

ALLOWED_HOSTS = frozenset({"argolink.io", "api.apimax.ai", "my.sepay.vn"})


class OutboundBlocked(RuntimeError):
    pass


_installed = False
_open = threading.local()
blocked: list[str] = []


def _is_local(host) -> bool:
    if host in (None, "", b""):
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    # Máy database của bản Docker, nằm trong mạng nội bộ của Docker.
    if host.lower() == "localhost" or host == os.environ.get("STUDIO_DB_HOST"):
        return True
    try:
        ip = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified


def _refuse(host) -> None:
    if not _is_local(host) and host not in getattr(_open, "hosts", ()):
        blocked.append(str(host))
        raise OutboundBlocked(f"Studio chặn kết nối ra ngoài máy: {host}")


def connect(host: str, timeout: float, *, issued_by_api: bool = False) -> socket.socket:
    """Mở TCP tới cổng 443 của một máy được phép.

    issued_by_api: địa chỉ do ArgoLink vừa cấp (chỗ tải ảnh lên, hoặc chuyển hướng khi tải
    video). Nó phải nằm trên Internet công cộng, để không bị lái vào mạng nội bộ.
    """
    if host not in ALLOWED_HOSTS and not issued_by_api:
        _refuse(host)
    _open.hosts = {host}
    try:
        found = list(dict.fromkeys(i[4][0] for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
        if issued_by_api and not all(ipaddress.ip_address(ip.split("%")[0]).is_global for ip in found):
            raise OutboundBlocked(f"Địa chỉ {host} không nằm trên Internet công cộng.")
        _open.hosts = {host, *found}
        problem: OSError = OSError(f"Không có địa chỉ cho {host}")
        for ip in found:
            try:
                return socket.create_connection((ip, 443), timeout)
            except OSError as exc:
                problem = exc
        raise problem
    finally:
        _open.hosts = frozenset()


def _hook(event: str, args: tuple) -> None:
    if event in ("socket.getaddrinfo", "socket.gethostbyname"):
        _refuse(args[0])
    elif event in ("socket.connect", "socket.sendto"):
        address = args[1]
        if isinstance(address, tuple):
            _refuse(address[0])


def install() -> None:
    global _installed
    if _installed:
        return
    _installed = True
    sys.addaudithook(_hook)

    # asyncio trên Windows nối bằng ConnectEx, không phát sự kiện socket.connect.
    try:
        from asyncio import windows_events
    except ImportError:
        return
    original = windows_events.IocpProactor.connect

    def guarded(self, conn: socket.socket, address):
        _refuse(address[0])
        return original(self, conn, address)

    windows_events.IocpProactor.connect = guarded
