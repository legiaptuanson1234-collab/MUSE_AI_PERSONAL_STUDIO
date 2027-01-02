"""Nghiệp vụ: hàng đợi, vòng lặp xử lý nền và lưu kết quả."""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
import uuid
from collections import Counter

from . import config, media_check
from .accounts import Accounts
from .cloud import ApiMaxRunner, CloudRunner
from .db import ACTIVE, Database
from .providers.base import EnvironmentProblem, ProviderError, VideoProvider, VideoRequest
from .providers.manager import ProviderManager

log = logging.getLogger("studio")


KEEP_TICK = 15  # giây giữa hai lần dọn video hết hạn


class NotEnoughMoney(Exception):
    pass


class Studio:
    def __init__(self, paths: config.Paths, providers: dict[str, VideoProvider], credentials=None):
        paths.ensure()
        self.paths = paths
        self.db = Database(paths.db)
        self.manager = ProviderManager(providers, self.db, credentials)
        self.providers = providers
        self.accounts = Accounts(self.db, paths)
        self.clouds = {pid: kind(self, providers[pid]) for pid, kind in (("argolink", CloudRunner), ("apimax", ApiMaxRunner))
                       if pid in providers and providers[pid].runs_itself}
        self.cloud = self.clouds.get("argolink")  # nguồn dùng cho khách
        self._create_lock = threading.Lock()
        self._step_lock = threading.Lock()  # huỷ và xử lý nền không được chạm cùng một tác vụ
        self._polled: dict[str, float] = {}
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._join_lock = threading.Lock()  # ghép tốn CPU, nên mỗi lúc một lần
        self._keeper: threading.Thread | None = None
        self._thread: threading.Thread | None = None

    # --- Thêm tác vụ --------------------------------------------------------------

    def create_job(self, **job) -> dict:
        return self.create_jobs([job])[0]

    def create_jobs(self, items: list[dict], user_id: str | None = None, hold: int | None = None, bulk: bool = False) -> list[dict]:
        """Thêm một hoặc nhiều tác vụ vào cuối hàng đợi: tất cả hoặc không tác vụ nào.

        Mỗi mục gồm request_id, mode, prompt, ratio, duration, images, options và tuỳ chọn
        provider_id, confirmed_cost_usd. bulk: người dùng đã xem tổng tiền của cả loạt và đồng ý. user_id và hold chỉ dùng cho khách: chủ video và số tiền giữ trong ví.
        """
        mine = [i for i in items if self._runs_itself(i.get("provider_id"))]
        runner = self.clouds[mine[0].get("provider_id") or self.db.settings()["provider"]] if mine else None
        if mine and len(items) > 1 and not (bulk and len(mine) == len(items) and len({i.get("provider_id") for i in items}) == 1):
            raise ProviderError(f"{runner.name} chỉ nhận từng video một. Tạo hàng loạt trả tiền đang bị khoá.")
        if mine and not self.db.get_by_request(items[0]["request_id"]):
            if self.manager.may_call(mine[0].get("provider_id")):
                runner.preflight(sum(i["duration"] for i in items))  # gọi mạng nên làm trước khi giữ khoá
        with self._create_lock:
            # Bấm hai lần hoặc trình duyệt gửi lại cùng yêu cầu thì trả về tác vụ cũ.
            existing = [self.db.get_by_request(i["request_id"]) for i in items]
            if all(existing):
                return existing
            if any(existing) or len({i["request_id"] for i in items}) < len(items):
                raise ProviderError("Danh sách có tác vụ đã được thêm trước đó.")
            settings = self.db.settings()
            groups: dict[str, tuple[VideoProvider, list, list]] = {}
            rows, now = [], time.time()
            for n, item in enumerate(items):
                provider, cost = self._price(item, settings)
                images = item["images"]
                confirmed = item.get("confirmed_cost_usd")
                _, costs, agreed = groups.setdefault(provider.info.id, (provider, [], []))
                costs.append(cost)
                agreed.append(confirmed)
                rows.append({
                    "id": uuid.uuid4().hex, "request_id": item["request_id"], "provider": provider.info.id,
                    "is_demo": provider.info.is_demo, "mode": item["mode"], "prompt": item["prompt"],
                    "ratio": item["ratio"], "duration": item["duration"], "images": images, "options": item["options"],
                    "status": "waiting", "progress": 0, "est_cost_usd": cost, "confirmed_cost_usd": confirmed, "user_id": user_id,
                    "created_at": now + n * 1e-5,  # giữ đúng thứ tự trong hàng đợi
                })
            if mine:
                runner.check_rules(rows[0], rows[0]["est_cost_usd"])
            for provider, costs, agreed in groups.values():
                self.manager.authorize(provider, costs, agreed, settings)
            if not self.db.insert_jobs(rows, hold):
                raise NotEnoughMoney("Ví không đủ token cho video này.")
        self._wake.set()
        if mine:
            runner.wake()
        return [self.db.get_job(r["id"]) for r in rows]

    def _runs_itself(self, provider_id: str | None) -> bool:
        provider = self.providers.get(provider_id or self.db.settings()["provider"])
        return provider is not None and provider.runs_itself

    def _price(self, item: dict, settings: dict) -> tuple[VideoProvider, float]:
        """Kiểm tra cấu hình và tính giá. Ném lỗi nếu nhà cung cấp không làm được."""
        provider = self.manager.for_new_job(item.get("provider_id") or settings["provider"])
        if provider.runs_itself and not item.get("provider_id"):
            raise ProviderError("Tác vụ trả tiền phải ghi rõ nhà cung cấp.")
        provider.check(VideoRequest(item["mode"], item["prompt"], item["ratio"], item["duration"],
                                    tuple(self.paths.uploads / i for i in item["images"]), item["options"]))
        return provider, self.manager.reference_cost(provider, item["duration"], settings)

    def edit_job(self, job_id: str, item: dict) -> dict | None:
        """Sửa tác vụ chưa chạy. Giữ nguyên vị trí trong hàng đợi."""
        with self._create_lock, self._step_lock:
            job = self.db.get_job(job_id)
            if job is None or job["deleted_at"]:
                return None
            if job["status"] != "waiting" or job["submitted_at"]:
                raise ProviderError("Chỉ sửa được tác vụ chưa chạy.")
            settings = self.db.settings()
            if self._runs_itself(job["provider"]) or self._runs_itself(item.get("provider_id")):
                raise ProviderError("Không sửa được tác vụ trả tiền, và không đổi tác vụ thường thành trả tiền. Hãy tạo video mới.")
            provider, cost = self._price(item, settings)
            confirmed = item.get("confirmed_cost_usd")
            # Tác vụ này đã được tính vào ngân sách với giá cũ, nên chỉ xét phần tăng thêm.
            same = provider.info.id == job["provider"]
            self.manager.authorize(provider, [cost], [confirmed], settings, credit=job["est_cost_usd"] if same else 0)
            self.db.update_job(job_id, provider=provider.info.id, is_demo=provider.info.is_demo, est_cost_usd=cost,
                               confirmed_cost_usd=confirmed,
                               **{k: item[k] for k in ("mode", "prompt", "ratio", "duration", "images", "options")})
        return self.db.get_job(job_id)

    def retry_job(self, job_id: str, request_id: str) -> dict | None:
        """Tạo tác vụ mới với đúng cấu hình cũ, chỉ khi người dùng bấm. Tác vụ cũ giữ nguyên trong lịch sử."""
        job = self.db.get_job(job_id)
        if job is None or job["deleted_at"]:
            return None
        if job["status"] not in ("failed", "cancelled"):
            raise ProviderError("Chỉ chạy lại được tác vụ thất bại hoặc đã huỷ.")
        if any(not (self.paths.uploads / name).is_file() for name in job["images"]):
            raise ProviderError("Ảnh của tác vụ này không còn trên máy. Hãy tạo lại và chọn ảnh khác.")
        # confirmed_cost_usd không được chép theo: API trả tiền phải được xác nhận lại.
        return self.create_job(request_id=request_id, provider_id=job["provider"],
                               **{k: job[k] for k in ("mode", "prompt", "ratio", "duration", "images", "options")})

    def join_videos(self, jobs: list[dict]) -> Path:
        """Ghép các video đã xong thành một file tạm; nơi gọi tự xoá file đó. Không tạo tác vụ, không gọi nhà cung cấp."""
        if len({j["ratio"] for j in jobs}) > 1:
            raise ProviderError("Các đoạn phải cùng khung hình mới ghép được.")
        if sum(j["duration"] for j in jobs) > config.MAX_JOIN_SECONDS:
            raise ProviderError(f"Tổng độ dài tối đa {config.MAX_JOIN_SECONDS} giây.")
        files = [self.paths.videos / f"{j['id']}.mp4" for j in jobs]
        if any(j["status"] != "completed" or j["deleted_at"] or not f.is_file() for j, f in zip(jobs, files)):
            raise ProviderError("Có video chưa xong hoặc không còn trên máy.")
        if not self._join_lock.acquire(blocking=False):
            raise ProviderError("Đang ghép một video khác. Bạn thử lại sau ít phút nhé.")
        target = self.paths.uploads / f"{uuid.uuid4().hex}.tmp"
        try:
            media_check.join(files, target)
        except media_check.BadVideo as exc:
            target.unlink(missing_ok=True)
            log.warning("Ghép video lỗi: %s", exc)
            raise ProviderError("Không ghép được các video này.") from exc
        finally:
            self._join_lock.release()
        return target

    # --- Xoá và khôi phục ------------------------------------------------------------

    def delete_jobs(self, ids: list[str]) -> dict:
        """Chuyển vào thùng rác. File chỉ bị dời đi, chưa bị xoá; chi phí vẫn được tính."""
        done, skipped = [], []
        for job_id in dict.fromkeys(ids):
            with self._step_lock:
                job = self.db.get_job(job_id)
                if job is None or job["deleted_at"]:
                    skipped.append({"id": job_id, "reason": "Không tìm thấy."})
                    continue
                if job["status"] in ACTIVE:
                    skipped.append({"id": job_id, "reason": "Tác vụ chưa xong. Hãy huỷ trước."})
                    continue
                source = self.paths.videos / f"{job_id}.mp4"
                if source.is_file():
                    try:
                        os.replace(source, self.paths.trash / source.name)
                    except OSError:
                        skipped.append({"id": job_id, "reason": "Video đang được phát hoặc chương trình khác đang mở."})
                        continue
                self.db.update_job(job_id, deleted_at=time.time())
                done.append(job_id)
        return {"done": done, "skipped": skipped}

    def restore_jobs(self, ids: list[str]) -> dict:
        done, skipped = [], []
        for job_id in dict.fromkeys(ids):
            with self._step_lock:
                job = self.db.get_job(job_id)
                source = self.paths.trash / f"{job_id}.mp4"
                if job is None or not job["deleted_at"] or not source.is_file():
                    skipped.append({"id": job_id, "reason": "Không còn trong thùng rác."})
                    continue
                os.replace(source, self.paths.videos / source.name)
                self.db.update_job(job_id, deleted_at=None)
                done.append(job_id)
        return {"done": done, "skipped": skipped}

    def purge_jobs(self, ids: list[str]) -> dict:
        """Xoá hẳn file trong thùng rác. Không khôi phục được. Dòng chi phí vẫn giữ."""
        done, skipped = [], []
        for job_id in dict.fromkeys(ids):
            with self._step_lock:
                job = self.db.get_job(job_id)
                if job is None or not job["deleted_at"]:
                    skipped.append({"id": job_id, "reason": "Không có trong thùng rác."})
                    continue
                try:
                    (self.paths.trash / f"{job_id}.mp4").unlink(missing_ok=True)
                    (self.paths.thumbs / f"{job_id}.jpg").unlink(missing_ok=True)
                except OSError:
                    skipped.append({"id": job_id, "reason": "Chương trình khác đang mở file."})
                    continue
                self.db.update_job(job_id, video_path=None)
                done.append(job_id)
        return {"done": done, "skipped": skipped}

    def empty_old_trash(self) -> None:
        days = self.db.settings()["trash_days"]
        if days:
            old, _ = self.db.search(deleted=True, limit=100000)
            self.purge_jobs([j["id"] for j in old if j["deleted_at"] < time.time() - days * 86400])

    # --- Hàng đợi -----------------------------------------------------------------

    def queue(self) -> dict:
        settings = self.db.settings()
        jobs = self.db.active_jobs()
        return {"paused": settings["queue_paused"], "note": settings["queue_note"],
                "running": [j["id"] for j in jobs if j["submitted_at"]],
                "pending": [j["id"] for j in jobs if not j["submitted_at"]]}

    def pause(self, note: str = "") -> None:
        """Ngừng bắt đầu tác vụ mới. Tác vụ đang chạy vẫn chạy tới khi xong."""
        self.db.save_settings({"queue_paused": True, "queue_note": note})

    def resume(self) -> None:
        self.db.save_settings({"queue_paused": False, "queue_note": ""})
        self._wake.set()
        for runner in self.clouds.values():
            runner.wake()

    def cancel_job(self, job_id: str, abandon: bool = False) -> dict | None:
        with self._step_lock:
            job = self.db.get_job(job_id)
            if job and job["status"] in ACTIVE and self._runs_itself(job["provider"]):
                runner = self.clouds[job["provider"]]
                if job["submitted_at"] and not abandon:
                    raise ProviderError(f"{runner.name} không có lệnh huỷ. Video đã gửi vẫn được tạo và tính tiền, nên Studio tiếp tục theo dõi để tải về.")
                if job["submitted_at"]:
                    self._finish(job, "cancelled", f"Bạn đã ngừng theo dõi. {runner.name} có thể vẫn tạo và tính tiền video này.")
                else:
                    runner._end(job, "cancelled", "Bạn đã huỷ trước khi gửi. Chưa mất tiền.", "none")
            elif job and job["status"] in ACTIVE:
                if job["provider_job_id"]:
                    self.manager.for_running_job(job["provider"]).cancel(job["provider_job_id"])
                self._finish(job, "cancelled", "Bạn đã huỷ tác vụ này.")
        self._wake.set()
        return self.db.get_job(job_id)

    def cancel_pending(self) -> int:
        """Bỏ mọi tác vụ chưa chạy; tác vụ đang chạy không bị đụng tới."""
        with self._step_lock:
            waiting = [j for j in self.db.active_jobs() if not j["submitted_at"]]
            for job in waiting:
                self._finish(job, "cancelled", "Bạn đã huỷ tác vụ này.")
        return len(waiting)

    # --- Xử lý nền ---------------------------------------------------------------

    def recover(self) -> None:
        """Gọi khi khởi động. Tác vụ đã có mã phía nhà cung cấp sẽ được theo dõi tiếp."""
        self.empty_old_trash()
        for leftover in self.paths.videos.glob("*.part"):  # bản chép dở, chưa bao giờ là video hoàn thành
            leftover.unlink(missing_ok=True)
        for job in self.db.active_jobs():
            if self._runs_itself(job["provider"]):
                continue  # CloudRunner tự nối lại bằng đúng mã cũ
            if job["submitted_at"] and not job["provider_job_id"]:
                # Tắt đúng lúc đang gửi: không biết yêu cầu đã tới nơi chưa. Không tự gửi
                # lại vì với API thật có thể bị tính tiền hai lần.
                self._finish(job, "failed",
                             "Ứng dụng bị tắt khi đang gửi yêu cầu. Studio không tự gửi lại để tránh tạo trùng.")

    def tick(self) -> bool:
        """Xử lý một lượt. Trả về True nếu còn việc phải theo dõi."""
        jobs = [j for j in self.db.active_jobs() if not self._runs_itself(j["provider"])]
        running: Counter[str] = Counter()
        for job in jobs:
            if job["provider_job_id"]:
                running[job["provider"]] += self._guard(job, self._poll)
        paused = self.db.settings()["queue_paused"]
        for job in jobs:
            if paused or job["provider_job_id"]:
                continue
            provider = self.providers.get(job["provider"])
            if provider and running[job["provider"]] >= provider.info.max_parallel:
                continue
            running[job["provider"]] += self._guard(job, self._submit)
        return bool(running.total() or (any(not self._runs_itself(j["provider"]) for j in self.db.active_jobs()) and not paused))

    def _guard(self, job: dict, step) -> int:
        """Chạy một bước; lỗi của tác vụ này không được làm dừng các tác vụ khác."""
        try:
            with self._step_lock:
                job = self.db.get_job(job["id"])
                if job["status"] not in ACTIVE:  # vừa bị huỷ
                    return 0
                return step(job)
        except ProviderError as exc:
            self._finish(job, "failed", str(exc))
            if isinstance(exc, EnvironmentProblem):
                self._hold_queue(job, str(exc))
        except sqlite3.OperationalError:
            log.exception("SQLite đang bận, thử lại ở lượt sau")
            return 1
        except Exception:
            log.exception("Lỗi khi xử lý tác vụ %s", job["id"])
            self._finish(job, "failed", "Lỗi nội bộ của Studio. Xem cửa sổ dòng lệnh để biết chi tiết.")
        return 0

    def _request(self, job: dict) -> VideoRequest:
        return VideoRequest(job["mode"], job["prompt"], job["ratio"], job["duration"],
                            tuple(self.paths.uploads / n for n in job["images"]), job["options"])

    def _submit(self, job: dict) -> int:
        if self.db.settings()["queue_paused"]:  # vừa bấm Tạm dừng
            return 0
        provider = self.manager.for_new_job(job["provider"])
        provider.upcoming([j["prompt"] for j in self.db.active_jobs()
                           if j["provider"] == job["provider"] and not j["submitted_at"] and j["id"] != job["id"]])
        self.db.update_job(job["id"], submitted_at=time.time())
        provider_job_id = provider.create(self._request(job))
        self.db.update_job(job["id"], provider_job_id=provider_job_id)
        return 1

    def _poll(self, job: dict) -> int:
        provider = self.manager.for_running_job(job["provider"])
        if time.time() - self._polled.get(job["id"], 0) < provider.info.poll_seconds:
            return 1
        self._polled[job["id"]] = time.time()
        status = provider.get_status(job["provider_job_id"])
        vram = {"vram": status.vram} if status.vram else {}
        if status.state == "failed":
            self._finish(job, "failed", status.error or "Nhà cung cấp báo lỗi không rõ nguyên nhân.",
                         metadata={**job["metadata"], **vram})
            if status.environment_error:
                self._hold_queue(job, status.error)
            return 0
        if status.state == "completed":
            self.db.update_job(job["id"], stage="Đang lưu vào thư viện", stage_key="saving")
            name = f"{job['id']}.mp4"
            final = self.paths.videos / name
            partial = final.with_suffix(".part")
            provider.download(job["provider_job_id"], self._request(job), partial)
            os.replace(partial, final)
            self._finish(
                job, "completed", None, progress=100, video_path=f"videos/{name}", metadata={**status.metadata, **vram},
                charged_cost_usd=job["est_cost_usd"] if provider.info.is_real_api else 0)
            provider.cleanup(job["provider_job_id"])
            return 0
        changes = {"status": status.state, "progress": status.progress, "stage": status.stage,
                   "stage_key": status.stage_key}
        if vram:
            changes["metadata"] = vram
        if changes := {k: v for k, v in changes.items() if job[k] != v}:
            self.db.update_job(job["id"], **changes)
        return 1

    def _hold_queue(self, job: dict, reason: str) -> None:
        """Lỗi do máy thì các tác vụ sau cũng hỏng theo. Giữ chúng lại chờ người dùng xử lý."""
        if any(j["provider"] == job["provider"] for j in self.db.active_jobs()):
            self.pause(f"Studio tự tạm dừng hàng đợi vì tác vụ vừa rồi báo: {reason}")

    def _finish(self, job: dict, status: str, error: str | None, **changes) -> None:
        self._polled.pop(job["id"], None)
        self.db.update_job(job["id"], status=status, error=error, stage=None, stage_key=None, finished_at=time.time(), **changes)
        self.accounts.sweep()

    def start(self) -> None:
        self.recover()
        self._thread = threading.Thread(target=self._loop, name="studio-worker", daemon=True)
        self._thread.start()
        for runner in self.clouds.values():
            runner.start()
        self._keeper = threading.Thread(target=self._keep_house, name="studio-keeper", daemon=True)
        self._keeper.start()

    def _keep_house(self) -> None:
        """Mỗi giờ: sao lưu, trả tiền còn sót, dọn phiên cũ và video quá hạn giữ. Hạn giữ tính bằng phút thì dọn video mỗi KEEP_TICK giây."""
        hourly = 0.0
        while not self._stop.is_set():
            try:
                due = time.monotonic() >= hourly
                if due:
                    hourly = time.monotonic() + 3600
                    self.accounts.sweep()
                    if self.accounts.on:
                        self.accounts.backup(self.db.settings()["backup_dir"])
                        self.accounts.forget_sessions()
                if self.accounts.on and (due or self.db.settings()["keep_minutes"]):
                    self.forget_old_videos()
            except Exception:
                log.exception("Lỗi khi dọn dẹp định kỳ")
            self._stop.wait(KEEP_TICK)

    @staticmethod
    def keep_periods(settings: dict) -> tuple[int, int]:
        """Số giây giữ video thường và video của trang Quy trình. 0: giữ mãi."""
        base = settings["keep_minutes"] * 60 or settings["keep_days"] * 86400
        return base, base and max(base, settings["flow_keep_minutes"] * 60)

    def _flow_state(self, user_id: str) -> tuple[bool, float]:
        """Khách còn video nào chưa xong không, và lúc cảnh quy trình gần nhất kết thúc (kể cả cảnh lỗi, để còn kịp chạy lại)."""
        with self.db.connect() as con:
            busy = con.execute("SELECT COUNT(*) FROM jobs WHERE user_id = ? AND status IN ('waiting', 'processing')", (user_id,)).fetchone()[0]
            last = con.execute("SELECT MAX(finished_at) FROM jobs WHERE user_id = ? AND options LIKE ?", (user_id, '%"flow": true%')).fetchone()[0]
        return bool(busy), last or 0

    def keep_until(self, job: dict, flows: dict | None = None) -> float | None:
        """Lúc video của khách hết hạn giữ. None: giữ mãi, là video của chủ, hoặc là cảnh quy trình mà khách còn video đang chạy.

        flows nhớ trạng thái từng khách trong một lượt xét nhiều video."""
        settings = self.db.settings()
        period, flow_period = self.keep_periods(settings)
        if not period or job["user_id"] in (None, self.accounts.owner_id()):
            return None
        made = ended = job["finished_at"] or 0
        if job["options"].get("flow"):
            flows = {} if flows is None else flows
            busy, last = flows.get(job["user_id"]) or flows.setdefault(job["user_id"], self._flow_state(job["user_id"]))
            if busy:
                return None
            period, ended = flow_period, max(ended, last)
        since = settings["keep_since"]
        return max(ended + period, since + max(period, settings["keep_grace"])) if made < since else ended + period

    def forget_old_videos(self) -> None:
        """Xoá hẳn video của khách quá hạn, kể cả bản khách đã bỏ vào thùng rác. Chỉ chạy khi chủ Studio đã đặt số ngày giữ.

        Video của chủ không bao giờ bị đụng tới."""
        period, _ = self.keep_periods(self.db.settings())
        if not period:
            return
        now, flows = time.time(), {}
        with self.db.connect() as con:
            old = [self.db._job(r) for r in con.execute("SELECT * FROM jobs WHERE user_id IS NOT NULL AND user_id <> ? AND status = 'completed' "
                                                        "AND finished_at < ? AND (deleted_at IS NULL OR video_path IS NOT NULL)", (self.accounts.owner_id() or "", now - period))]
        rows = [j for j in old if (until := self.keep_until(j, flows)) is not None and until < now]
        gone = self.delete_jobs([r["id"] for r in rows if not r["deleted_at"]])["done"]
        gone = self.purge_jobs(gone + [r["id"] for r in rows if r["deleted_at"]])["done"]
        self._forget_ref_videos(gone)

    def _forget_ref_videos(self, job_ids: list[str]) -> None:
        """Xoá video mẫu khách đã tải lên cho những video vừa xoá, trừ file còn được video khác, video mẫu hay mẫu quy trình dùng."""
        names = {n for i in job_ids for n in self.db.get_job(i)["options"].get("ref_videos") or []}
        if not names:
            return
        with self.db.connect() as con:
            used = [r["options"] or "" for r in con.execute("SELECT options FROM jobs WHERE deleted_at IS NULL")]
            used += [r["setup"] for r in con.execute("SELECT setup FROM samples")]
        used += [p.read_text(encoding="utf-8") for p in self.paths.flows.rglob("*.json")]
        for name in names:
            if not any(name in text for text in used):
                try:
                    (self.paths.uploads / name).unlink(missing_ok=True)
                except OSError:
                    log.warning("Chưa xoá được video mẫu %s", name)

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=10)
        for runner in self.clouds.values():
            runner.stop()
        if self._keeper:
            self._keeper.join(timeout=10)
        for provider in self.providers.values():
            provider.shutdown()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                busy = self.tick()
            except Exception:
                log.exception("Lỗi vòng lặp xử lý")
                busy = True
            self._wake.wait(0.4 if busy else None)
