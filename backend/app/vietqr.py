"""Mã VietQR cho từng lần nạp, tạo ngay trên máy: số tài khoản không gửi cho dịch vụ tạo QR nào.

Bản thân mã QR ngân hàng không có hạn. Hạn giờ là của yêu cầu nạp, do accounts.py giữ.
"""

from __future__ import annotations

import re

# Mã BIN của Napas, đọc từ danh sách công khai của VietQR ngày 30/12/2026, chỉ gồm nơi nhận được chuyển khoản.
BANKS = {
    "970436": "Vietcombank", "970422": "MB Bank", "970407": "Techcombank", "970415": "VietinBank", "970418": "BIDV", "970405": "Agribank",
    "970416": "ACB", "970432": "VPBank", "970423": "TPBank", "970403": "Sacombank", "970437": "HDBank", "970441": "VIB", "970443": "SHB",
    "970431": "Eximbank", "970426": "MSB", "970448": "OCB", "970440": "SeABank", "970449": "LPBank", "970428": "Nam A Bank", "970409": "Bac A Bank",
    "970412": "PVcomBank", "970425": "ABBANK", "970427": "VietABank", "970419": "NCB", "970454": "BVBank", "970452": "KienlongBank", "970429": "SCB",
    "970433": "VietBank", "970438": "BaoViet Bank", "970430": "PGBank", "970400": "SaigonBank", "970446": "Co-opBank", "970414": "MBV",
    "970424": "Shinhan Bank", "970457": "Woori Bank", "970434": "Indovina Bank", "422589": "CIMB", "546034": "Cake", "546035": "Ubank", "963388": "Timo",
}
ACCOUNT = re.compile(r"[0-9A-Za-z]{4,19}")


def clean_account(text: str) -> str:
    return re.sub(r"[\s.\-]", "", text)


def _crc(text: str) -> str:
    crc = 0xFFFF
    for byte in text.encode("ascii"):
        crc ^= byte << 8
        for _ in range(8):
            crc = (crc << 1 ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return f"{crc:04X}"


def payload(bank_bin: str, account: str, amount: int, content: str) -> str:
    """Chuỗi EMVCo mà ứng dụng ngân hàng đọc. Sai số tài khoản là tiền đi nhầm, nên thiếu gì thì từ chối."""
    account = clean_account(account)
    if bank_bin not in BANKS or not ACCOUNT.fullmatch(account) or amount < 1 or not re.fullmatch(r"[0-9A-Z]{1,25}", content):
        raise ValueError("Thông tin nhận tiền chưa đủ để tạo mã QR.")
    item = lambda key, value: f"{key}{len(value):02d}{value}"  # noqa: E731
    receiver = item("00", "A000000727") + item("01", item("00", bank_bin) + item("01", account)) + item("02", "QRIBFTTA")
    text = (item("00", "01") + item("01", "12") + item("38", receiver) + item("53", "704") + item("54", str(amount)) + item("58", "VN")
            + item("62", item("08", content)) + "6304")
    return text + _crc(text)


# --- Vẽ mã QR (ISO/IEC 18004), kiểu byte, mức sửa lỗi M, phiên bản 1 tới 10 -------------------------------------------

_TOTAL = (26, 44, 70, 100, 134, 172, 196, 242, 292, 346)
_ECC = (10, 16, 26, 18, 24, 16, 18, 22, 22, 26)
_BLOCKS = (1, 1, 1, 2, 2, 4, 4, 4, 5, 5)
_ALIGN = ((), (6, 18), (6, 22), (6, 26), (6, 30), (6, 34), (6, 22, 38), (6, 24, 42), (6, 26, 46), (6, 28, 50))
_MASKS = (lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3, lambda x, y: (x + y) % 3, lambda x, y: (x // 3 + y // 2) % 2,
          lambda x, y: x * y % 2 + x * y % 3, lambda x, y: (x * y % 2 + x * y % 3) % 2, lambda x, y: ((x + y) % 2 + x * y % 3) % 2)


def _mul(a: int, b: int) -> int:
    out = 0
    for i in range(7, -1, -1):
        out = out << 1 ^ (out >> 7) * 0x11D ^ (b >> i & 1) * a
    return out


def _codewords(data: bytes, version: int) -> list[int]:
    total, ecc, blocks = _TOTAL[version - 1], _ECC[version - 1], _BLOCKS[version - 1]
    room = total - ecc * blocks
    bits = "0100" + format(len(data), "016b" if version > 9 else "08b") + "".join(format(b, "08b") for b in data)
    bits += "0" * min(4, room * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(room - len(words))]

    divisor, root = [0] * (ecc - 1) + [1], 1
    for _ in range(ecc):
        for j in range(ecc):
            divisor[j] = _mul(divisor[j], root) ^ (divisor[j + 1] if j + 1 < ecc else 0)
        root = _mul(root, 2)
    short, size, at, parts = blocks - total % blocks, total // blocks, 0, []
    for i in range(blocks):
        chunk = words[at:at + size - ecc + (i >= short)]
        at += len(chunk)
        rest = [0] * ecc
        for b in chunk:
            factor = b ^ rest.pop(0)
            rest.append(0)
            rest = [r ^ _mul(d, factor) for r, d in zip(rest, divisor)]
        parts.append((chunk, rest))
    longest = max(len(p[0]) for p in parts)
    return [p[0][i] for i in range(longest) for p in parts if i < len(p[0])] + [p[1][i] for i in range(ecc) for p in parts]


def _penalty(grid: list[list[int]]) -> int:
    size, score = len(grid), 0
    lines = ["".join(map(str, row)) for row in grid]
    lines += ["".join(map(str, col)) for col in zip(*grid)]
    for line in lines:
        score += sum(len(run) - 2 for run in re.findall(r"0{5,}|1{5,}", line))
        padded = "0000" + line + "0000"
        score += 40 * sum(padded.startswith(p, i) for i in range(len(padded)) for p in ("10111010000", "00001011101"))
    score += 3 * sum(grid[y][x] == grid[y][x + 1] == grid[y + 1][x] == grid[y + 1][x + 1] for y in range(size - 1) for x in range(size - 1))
    dark = sum(map(sum, grid)) * 100 / size ** 2
    return score + 10 * int(abs(dark - 50) // 5)


def matrix(text: str) -> list[list[int]]:
    data = text.encode("ascii")
    version = next((v for v in range(1, 11) if len(data) + (3 if v > 9 else 2) <= _TOTAL[v - 1] - _ECC[v - 1] * _BLOCKS[v - 1]), None)
    if version is None:
        raise ValueError("Nội dung quá dài cho mã QR.")
    size = version * 4 + 17
    grid, fixed = [[0] * size for _ in range(size)], [[False] * size for _ in range(size)]

    def put(x: int, y: int, dark) -> None:
        if 0 <= x < size and 0 <= y < size:
            grid[y][x], fixed[y][x] = int(bool(dark)), True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    places = _ALIGN[version - 1]
    for cx in places:
        for cy in places:
            if (cx, cy) not in ((6, 6), (6, size - 7), (size - 7, 6)):
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        put(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
    if version >= 7:
        rest = version
        for _ in range(12):
            rest = rest << 1 ^ (rest >> 11) * 0x1F25
        for i in range(18):
            a, b = size - 11 + i % 3, i // 3
            put(a, b, (version << 12 | rest) >> i & 1)
            put(b, a, (version << 12 | rest) >> i & 1)

    def form(mask: int) -> None:
        rest = mask  # mức M có mã 00
        for _ in range(10):
            rest = rest << 1 ^ (rest >> 9) * 0x537
        bits = (mask << 10 | rest) ^ 0x5412
        bit = lambda i: bits >> i & 1  # noqa: E731
        for i in range(6):
            put(8, i, bit(i))
        put(8, 7, bit(6))
        put(8, 8, bit(7))
        put(7, 8, bit(8))
        for i in range(9, 15):
            put(14 - i, 8, bit(i))
        for i in range(8):
            put(size - 1 - i, 8, bit(i))
        for i in range(8, 15):
            put(8, size - 15 + i, bit(i))
        put(8, size - 8, 1)

    form(0)
    stream = "".join(format(w, "08b") for w in _codewords(data, version))
    at = 0
    for right in range(size - 1, 0, -2):
        right -= right <= 6
        for step in range(size):
            for x in (right, right - 1):
                y = size - 1 - step if (right + 1) & 2 == 0 else step
                if not fixed[y][x] and at < len(stream):
                    grid[y][x] = int(stream[at])
                    at += 1
    best = None
    plain = [row[:] for row in grid]
    for mask, rule in enumerate(_MASKS):
        grid[:] = [[c ^ (not fixed[y][x] and not rule(x, y)) for x, c in enumerate(row)] for y, row in enumerate(plain)]
        form(mask)
        score = _penalty(grid)
        if best is None or score < best[0]:
            best = score, [row[:] for row in grid]
    return best[1]


def svg(text: str) -> str:
    grid = matrix(text)
    size = len(grid) + 8  # viền trắng 4 ô mỗi bên
    path = "".join(f"M{x + 4} {y + 4}h1v1h-1z" for y, row in enumerate(grid) for x, dark in enumerate(row) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size * 8}" height="{size * 8}" shape-rendering="crispEdges">'
            f'<path fill="#fff" d="M0 0h{size}v{size}H0z"/><path d="{path}"/></svg>')
