"""Đặt lại mật khẩu chủ Studio, chỉ chạy được trên chính máy này. Mật khẩu tạm hiện một lần và phải đổi khi đăng nhập."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config
from app.accounts import Accounts, code
from app.db import Database

paths = config.default_paths()
accounts = Accounts(Database(paths.db), paths)
owner = next((u for u in accounts.customers() if u["role"] == "owner"), None)
if owner is None:
    print("Studio chua co tai khoan chu. Hay mo Studio va tao tai khoan.")
else:
    temporary = "-".join(code("", 4) for _ in range(3))
    accounts._set_password(owner["id"], temporary, True)
    print(f"Ten dang nhap: {owner['username']}\nMat khau tam:  {temporary}\nDang nhap roi doi mat khau ngay.")
