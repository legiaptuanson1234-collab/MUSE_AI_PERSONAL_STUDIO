"""Stop hook của Claude Code: nhắc ghi nhật ký, rồi tự commit và đẩy lên GitHub.

1. Mã đã đổi mà docs/WORKLOG.md chưa được cập nhật: nhắc agent ghi (mỗi lượt một lần).
2. Còn lại: commit mọi thay đổi không bị .gitignore chặn và push nhánh hiện tại.
   Thấy file riêng tư hay chuỗi giống khoá thì KHÔNG commit, chỉ báo.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "docs" / "WORKLOG.md"
FOLDERS = ("backend", "frontend", "tests")
FILES = ("Dockerfile", "compose.yaml", "requirements.txt", "requirements-docker.txt", "START_STUDIO.bat")

PRIVATE = re.compile(r"(^|/)(\.env[^/]*|BAN_GIAO[^/]*|[^/]*\.(db|enc|key|pem))$|^(storage|backups|benchmarks)/")
SECRET = re.compile(r"sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AIza[0-9A-Za-z_-]{30,}"
                    r"|-----BEGIN [A-Z ]*PRIVATE KEY|POSTGRES_PASSWORD=[0-9a-f]{16,}")


def newer_than_log():
    since = LOG.stat().st_mtime if LOG.is_file() else 0
    paths = [ROOT / f for f in FILES]
    for folder in FOLDERS:
        paths += [p for p in (ROOT / folder).rglob("*") if "__pycache__" not in p.parts]
    return sorted(str(p.relative_to(ROOT)) for p in paths if p.is_file() and p.stat().st_mtime > since)


def git(*args, check=True):
    run = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=90, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if check and run.returncode:
        raise RuntimeError(f"git {args[0]}: {run.stderr.strip()[-300:]}")
    return run.stdout.strip()


def sync():
    """Trả về lời báo cho chủ dự án, hoặc None nếu không có gì để làm."""
    git("add", "-A")
    staged = git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
    added = "\n".join(line for line in git("diff", "--cached", "-U0", "--no-color").splitlines() if line.startswith("+"))
    bad = [f for f in staged if PRIVATE.search(f)]
    if bad or SECRET.search(added):
        git("reset", "-q")
        return f"KHÔNG đẩy lên git: {'file riêng tư ' + ', '.join(bad[:5]) if bad else 'có chuỗi giống khoá bí mật'}. Cần xem lại."
    changed = git("diff", "--cached", "--name-only").splitlines()
    if changed:
        who = [] if git("config", "user.name", check=False) else ["-c", "user.name=MUSE Studio", "-c", "user.email=studio@localhost"]
        names = ", ".join(Path(f).name for f in changed[:5]) + (f" (+{len(changed) - 5})" if len(changed) > 5 else "")
        git(*who, "commit", "-q", "-m", f"Cập nhật {time.strftime('%d/%m/%Y %H:%M')}: {names}",
            "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
    if not git("log", "--oneline", "@{upstream}..HEAD", check=False):
        return None
    git("push", "-q")
    return f"Đã đẩy lên GitHub ({git('rev-parse', '--short', 'HEAD')})."


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    changed = [] if event.get("stop_hook_active") else newer_than_log()
    if changed:
        more = f" và {len(changed) - 8} file khác" if len(changed) > 8 else ""
        print(json.dumps({"decision": "block", "reason":
            f"Mã đã đổi sau lần ghi nhật ký cuối: {', '.join(changed[:8])}{more}. "
            "Cập nhật docs/WORKLOG.md (đã làm gì, kiểm tra thế nào, còn dở gì) và docs/PROJECT.md nếu hiện trạng đổi."}))
        return
    try:
        message = sync()
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        message = f"Chưa đẩy được lên git: {exc}"
    if message:
        print(json.dumps({"systemMessage": message}))


if __name__ == "__main__":
    main()
