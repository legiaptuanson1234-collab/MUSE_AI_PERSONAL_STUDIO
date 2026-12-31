"""Thống kê cho chủ Studio: video của khách và video của chủ, tách riêng. Chỉ đọc, chỉ dùng số có thật trong database.

Tác vụ không có người đặt, hoặc do chính tài khoản chủ đặt ở trang khách, là của chủ. Còn lại là của khách.
Video đã xoá khỏi thư viện vẫn được tính, vì tiền đã chi.
"""
from __future__ import annotations

import csv
import io
import time

from . import reasons
from .accounts import job_code
from .db import Database, day_start

ACTIVE = ("waiting", "processing")
STATUS = {"waiting": "Đang chờ", "processing": "Đang tạo", "completed": "Xong", "failed": "Lỗi", "cancelled": "Đã huỷ"}
WHO = {"customers": "Khách", "mine": "Của tôi"}


def load(db: Database, since: float) -> list[dict]:
    """Mọi tác vụ thật từ mốc since, mới nhất trước, kèm người đặt và số tiền khách đã trả."""
    with db.connect() as con:
        jobs = [db._job(r) for r in con.execute("SELECT * FROM jobs WHERE created_at >= ? AND is_demo = 0 ORDER BY created_at DESC, id", (since,))]
        users = {r["id"]: dict(r) for r in con.execute("SELECT id, name, role FROM users")}
        paid = {r["job_id"]: -r["total"] for r in con.execute(
            "SELECT job_id, SUM(amount) AS total FROM ledger WHERE job_id IS NOT NULL AND kind IN ('hold', 'refund') GROUP BY job_id")}
    usd_vnd = db.settings()["usd_vnd"]
    for job in jobs:
        user = users.get(job["user_id"])
        job["who"] = "mine" if job["user_id"] is None or (user and user["role"] == "owner") else "customers"
        job["user_name"] = user["name"] if user and job["who"] == "customers" else None
        job["cost_vnd"] = job["charged_cost_usd"] * usd_vnd
        # Video đang chạy mới chỉ giữ tiền, chưa phải doanh thu. Chủ tự đặt thì không phải bán hàng.
        job["revenue_vnd"] = paid.get(job["id"], 0) if job["who"] == "customers" and job["status"] not in ACTIVE else 0
        job["seconds"] = float(job["metadata"].get("video_seconds") or job["duration"]) if job["status"] == "completed" else 0
        job["wait_seconds"] = job["finished_at"] - job["created_at"] if job["status"] == "completed" and job["finished_at"] else None
        job["unclear"] = (job["cloud"].get("charge") or {}).get("state") == "unknown" and job["status"] not in ACTIVE
    return jobs


def summary(jobs: list[dict]) -> dict:
    count = lambda *names: sum(j["status"] in names for j in jobs)
    completed, failed = count("completed"), count("failed")
    waits = [j["wait_seconds"] for j in jobs if j["wait_seconds"] is not None]
    cost, revenue = sum(j["cost_vnd"] for j in jobs), sum(j["revenue_vnd"] for j in jobs)
    return {"total": len(jobs), "completed": completed, "failed": failed, "cancelled": count("cancelled"), "active": count(*ACTIVE),
            "success_percent": round(100 * completed / (completed + failed), 1) if completed + failed else None,
            "seconds": sum(j["seconds"] for j in jobs), "wait_seconds": sum(waits) / len(waits) if waits else None,
            "cost_vnd": cost, "revenue_vnd": revenue, "profit_vnd": revenue - sum(j["cost_vnd"] for j in jobs if j["who"] == "customers"),
            "unclear": sum(j["unclear"] for j in jobs)}


def grouped(jobs: list[dict], key) -> dict:
    groups: dict = {}
    for job in jobs:
        groups.setdefault(key(job), []).append(job)
    return groups


def pick(jobs: list[dict], who: str) -> list[dict]:
    return jobs if who == "all" else [j for j in jobs if j["who"] == who]


def row(job: dict) -> dict:
    keep = ("id", "who", "user_id", "user_name", "provider", "status", "prompt", "duration", "ratio", "created_at", "wait_seconds",
            "cost_vnd", "revenue_vnd", "unclear")
    return {**{k: job[k] for k in keep}, "code": job_code(job["id"]), "reason": reasons.of(job), "deleted": bool(job["deleted_at"])}


def since(days: int) -> float:
    """0 giờ của ngày đầu tiên trong kỳ, tính cả hôm nay. Lấy giữa trưa rồi lùi, để ngày đổi giờ không làm lệch."""
    return day_start(day_start() + 43200 - (days - 1) * 86400)


def report(db: Database, days: int, who: str) -> dict:
    now, start = time.time(), since(days)
    every = load(db, start - days * 86400)
    current = [j for j in every if j["created_at"] >= start]
    # Kỳ trước chỉ lấy tới đúng giờ này, để nửa ngày hôm nay không bị so với trọn ngày hôm qua.
    before = [j for j in every if j["created_at"] < min(start, now - days * 86400)]
    chosen = pick(current, who)
    daily = [{"day": day, **{k: s[k] for k in ("total", "completed", "failed", "cancelled", "active", "seconds", "cost_vnd", "revenue_vnd")},
              **{side: len(pick(jobs, side)) for side in WHO}}
             for day, jobs in sorted(grouped(chosen, lambda j: time.strftime("%Y-%m-%d", time.localtime(j["created_at"]))).items())
             for s in [summary(jobs)]]
    order = lambda rows: sorted(rows, key=lambda r: (-r["total"], str(r.get("name") or r.get("provider") or "")))
    bad = grouped([j for j in chosen if reasons.of(j)], lambda j: reasons.of(j)["code"])
    return {"today": time.strftime("%Y-%m-%d"), "days": days, "who": who, "now": summary(chosen), "before": summary(pick(before, who)),
            "sides": {side: summary(pick(current, side)) for side in WHO}, "daily": daily,
            "by_model": order({"provider": p, **summary(jobs)} for p, jobs in grouped(chosen, lambda j: j["provider"]).items()),
            "by_customer": order({"user_id": u, "name": jobs[0]["user_name"] or "Tài khoản đã xoá", "last_at": jobs[0]["created_at"], **summary(jobs)}
                                 for u, jobs in grouped(pick(chosen, "customers"), lambda j: j["user_id"]).items()),
            "reasons": sorted(({"code": code, "title": reasons.REASONS[code][0], "fix": reasons.REASONS[code][2], "count": len(jobs), "last_id": jobs[0]["id"],
                                **{side: len(pick(jobs, side)) for side in WHO}} for code, jobs in bad.items()), key=lambda r: -r["count"])}


def videos(db: Database, days: int, who: str, status: str | None, limit: int, offset: int) -> dict:
    jobs = [j for j in pick(load(db, since(days)), who) if status is None or (j["status"] in ACTIVE if status == "active" else j["status"] == status)]
    return {"items": [row(j) for j in jobs[offset:offset + limit]], "total": len(jobs)}


def table(db: Database, days: int, who: str, names: dict[str, str]) -> bytes:
    """Bảng CSV mở được bằng Excel. Chữ do khách nhập không được chạy như công thức."""
    text = lambda v: f"'{v}" if (v := " ".join(str(v or "").split()))[:1] in ("=", "+", "-", "@") else v
    out = io.StringIO()
    write = csv.writer(out)
    write.writerow(["Mã", "Ngày giờ", "Của ai", "Khách", "Mô hình", "Trạng thái", "Giây đặt", "Giây nhận", "Chờ (giây)", "Khách trả (đồng)", "Tiền gốc (đồng)", "Lỗi", "Mô tả"])
    for j in pick(load(db, since(days)), who):
        write.writerow([job_code(j["id"]), time.strftime("%Y-%m-%d %H:%M", time.localtime(j["created_at"])), WHO[j["who"]], text(j["user_name"]),
                        names.get(j["provider"], j["provider"]), STATUS[j["status"]], j["duration"], round(j["seconds"]),
                        "" if j["wait_seconds"] is None else round(j["wait_seconds"]), round(j["revenue_vnd"]), round(j["cost_vnd"]),
                        (reasons.of(j) or {}).get("title", ""), text(j["prompt"])])
    return out.getvalue().encode("utf-8-sig")
