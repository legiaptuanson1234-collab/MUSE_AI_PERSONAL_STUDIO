"""Vòng xử lý riêng cho video ArgoLink, tách hẳn khỏi hàng đợi của Wan và Demo.

Nguyên tắc: một lần bấm xác nhận là nhiều nhất một video bị tính tiền.
- Idempotency-Key là mã tác vụ, và nội dung yêu cầu được ghi vào database trước khi gửi.
- Không có câu trả lời thì chỉ gửi lại đúng yêu cầu đó, cùng Idempotency-Key và cùng API Key.
- Đã có request_id thì không bao giờ gửi yêu cầu tạo nữa; lỗi mạng chỉ làm chậm việc hỏi trạng thái.
- Tác vụ thất bại không được tự chạy lại.
Mỗi nhà cung cấp có một vòng riêng: CloudRunner cho ArgoLink, ApiMaxRunner cho APIMax.
"""
from __future__ import annotations

import logging
import os
import threading
import time

from . import config, media_check
from .credentials import CredentialError
from .db import ACTIVE
from .providers.argolink import MEDIA, MODEL_NAME, REQUEST_ID, ArgoLinkProvider, number
from .providers.argolink_client import MODEL, ApiError, NetworkProblem
from .providers.base import CostNotConfirmed, ProviderError

log = logging.getLogger("studio")

PROBLEMS = (ApiError, NetworkProblem, CredentialError, ProviderError)
# Máy chủ đã từ chối rõ ràng: chưa có video nào được tạo, chưa mất tiền.
REJECTED = {400, 401, 402, 403, 404, 405, 413, 415, 422, 429}
RESEND_WINDOW = 30 * 60  # quá mức này thì không tự gửi lại nữa, vì tài liệu không nói Idempotency-Key được nhớ bao lâu
RESEND_WAIT = (5, 15, 30, 60, 120, 300)
MAX_DOWNLOADS = 8
BUSY_WAIT = (30, 60, 120, 300)  # nhà cung cấp báo quá tải: nghỉ chừng này giây rồi gửi tiếp
BUSY_GROW = 15 * 60  # yên được chừng này thì thử gửi thêm một video cùng lúc
BUSY_LIMIT = 6 * 3600  # một video bị từ chối suốt chừng này thì thôi chờ, hoàn tiền
SETTLE_WAIT = (0, 5, 10, 20, 40, 60)
KEEP_DAYS = 7


class CloudRunner:
    kept = "Video còn trên ArgoLink 7 ngày"

    def __init__(self, studio, provider: ArgoLinkProvider):
        self.studio, self.provider, self.db = studio, provider, studio.db
        self.id, self.name = provider.info.id, provider.maker
        self.poll_seconds = provider.info.poll_seconds
        self.time_scale = 1.0  # bộ kiểm thử rút ngắn thời gian chờ
        self._due: dict[str, float] = {}
        self._tries: dict[str, int] = {}
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread: threading.Thread | None = None
        # Nhà cung cấp không nói mức nhận cùng lúc, nên học từ những lần bị từ chối. Mở lại Studio thì học lại.
        self._cap: int | None = None
        self._hold, self._rejected_at, self._rejects = 0.0, 0.0, 0

    # --- Quy tắc trước khi nhận tác vụ -----------------------------------------------------------

    def jobs(self) -> list[dict]:
        return [j for j in self.db.active_jobs() if j["provider"] == self.id]

    def lanes(self) -> int:
        """Số video được chạy cùng lúc. Chưa có tài khoản khách thì luôn là một."""
        return self.db.settings()["parallel_videos"] if self.db.accounts_on else 1

    def room(self) -> int:
        """Số video gửi cùng lúc ngay lúc này: theo số chủ đặt, thấp hơn nếu nhà cung cấp vừa báo quá tải."""
        lanes = self.lanes()
        if self._cap is not None and time.time() - self._rejected_at > BUSY_GROW * self.time_scale:
            self._cap, self._rejected_at = self._cap + 1, time.time()
        if self._cap is not None and self._cap >= lanes:
            self._cap = None
        return self._cap or lanes

    def queue(self) -> list[dict]:
        """Video đã gửi đứng trước. Phần còn lại chia lượt giữa các khách, để một loạt lớn không chặn người chỉ tạo một video."""
        turn: dict[str | None, int] = {}
        ranked = []
        for job in sorted(self.jobs(), key=lambda j: (not j["submitted_at"], j["created_at"])):
            n = turn[job["user_id"]] = turn.get(job["user_id"], 0) + 1
            ranked.append((0 if job["submitted_at"] else 1, 0 if job["submitted_at"] else n, job["created_at"], job))
        return [r[-1] for r in sorted(ranked, key=lambda r: r[:3])]

    def test_state(self) -> dict:
        """Chế độ thử: chỉ một video, đúng một cấu hình, dưới 0,04 USD."""
        spent = [j for j in self.db.provider_jobs(self.id) if (j["cloud"].get("charge") or {}).get("state") not in (None, "none", "released")]
        return {"on": self.db.settings()["argolink_test_mode"], "used": bool(spent),
                "passed": any(j["status"] == "completed" for j in spent), "limit_usd": config.FIRST_TEST_LIMIT_USD, "job_id": spent[0]["id"] if spent else None}

    def check_rules(self, job: dict, cost: float) -> None:
        others = [j for j in self.jobs() if j["id"] != job.get("id")]
        if self.db.accounts_on:  # có khách thì xếp hàng: nhận nhiều, nhưng vẫn chỉ gửi từng video một
            others = [j for j in others if j["submitted_at"]] if job["status"] != "waiting" else []
        if len(others) >= self.lanes():
            raise ProviderError(f"Đang có một video {self.name} chưa xong. Mỗi lần chỉ tạo một video.")
        test = self.test_state()
        if not test["on"]:
            return
        if test["used"]:
            raise ProviderError(f"Lượt thử đầu tiên đã dùng. Muốn tạo thêm, hãy tắt chế độ thử trong Cài đặt, mục {self.name}.")
        if (job["mode"], job["duration"], job["ratio"], job["options"].get("audio", True)) != ("text_to_video", 4, "16:9", True):
            raise ProviderError("Lần thử đầu tiên chỉ được: Text to Video, 4 giây, 16:9, có âm thanh.")
        if cost > config.FIRST_TEST_LIMIT_USD + 1e-9:
            raise ProviderError(f"Video thử giá {cost:.5f} USD, vượt mức {config.FIRST_TEST_LIMIT_USD:.2f} USD của lần thử đầu.")

    def preflight(self, duration: int) -> dict:
        """Giá và số dư mới nhất, đọc ngay trước khi hỏi người dùng. Không tạo video."""
        try:
            price = self.provider.refresh_price(5)
            balance = self.provider.refresh_balance(5)
        except (ApiError, NetworkProblem, CredentialError) as exc:
            raise ProviderError(f"Chưa tạo được video, chưa mất tiền. {self.provider.explain(exc)[1]}") from None
        cost = self.provider.estimate_cost(duration)
        if balance["available"] < cost:
            raise ProviderError(f"Số dư khả dụng {balance['available']:.4f} USD không đủ cho video {cost:.5f} USD.")
        return {"cost_usd": cost, "usd_per_second": price.usd_per_second, "price_state": price.state, "revision": price.revision,
                "price_checked_at": price.checked_at, "balance": balance}

    # --- Vòng chạy ----------------------------------------------------------------------------------

    def start(self) -> None:
        self.recover()
        self._thread = threading.Thread(target=self._loop, name="studio-cloud", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=10)

    def wake(self) -> None:
        self._wake.set()

    def recover(self) -> None:
        """Mở Studio không bao giờ được tự tạo video mất tiền mới."""
        for job in self.jobs():
            if not job["submitted_at"]:
                self._end(job, "cancelled", "Studio đã khởi động lại trước khi gửi yêu cầu. Chưa có gì được gửi và chưa mất tiền.", "none")

    def _loop(self) -> None:
        if self.provider.has_key():  # chỉ đọc, để biết ngay key còn dùng được không
            for read in (self.provider.refresh_price, self.provider.refresh_balance):
                try:
                    read(30)
                except PROBLEMS:
                    pass
        while not self._stop.is_set():
            self._wake.clear()
            try:
                busy = self.step()
            except Exception:
                log.exception(f"Lỗi vòng xử lý {self.name}")
                busy = True
            self._wake.wait(0.5 * min(1, self.time_scale * 10) if busy else None)

    def _line_busy(self) -> bool:
        """Hết chỗ: tính cả video còn đang đối chiếu tiền, vì hai video chồng nhau thì không đối chiếu riêng được."""
        return self.room() <= sum(bool(j["submitted_at"] if j["status"] in ACTIVE else (j["cloud"].get("charge") or {}).get("state") == "pending")
                   for j in self.db.provider_jobs(self.id))

    def _overlapped(self, job: dict) -> bool:
        """Có video khác chạy trong lúc video này chạy, nên số dư ví thay đổi vì cả hai."""
        end = job["finished_at"] or time.time()
        return any(j["id"] != job["id"] and j["submitted_at"] and j["submitted_at"] < end and (j["finished_at"] or end) > job["submitted_at"]
                   for j in self.db.provider_jobs(self.id))

    def step(self) -> bool:
        paused = self.db.settings()["queue_paused"]
        for job in self.queue():
            if self._stop.is_set():
                return False
            if not job["submitted_at"]:
                if not paused and time.time() >= self._hold and not (self.db.accounts_on and self._line_busy()):
                    self._guard(job, self._submit)
            elif not job["provider_job_id"]:
                if self._is_due(job):
                    self._guard(job, self._resend)
            elif self._is_due(job):
                self._guard(job, self._poll)
        unsettled = [j for j in self.db.provider_jobs(self.id) if (j["cloud"].get("charge") or {}).get("state") == "pending" and j["status"] not in ACTIVE]
        for job in unsettled:
            if self._is_due(job):
                self._guard(job, self._settle)
        return bool(self.jobs() or unsettled)

    def _guard(self, job: dict, action) -> None:
        try:
            action(job)
        except Exception:
            # Không đánh dấu thất bại: có thể đã mất tiền. Chờ rồi thử lại đúng bước đó.
            log.exception(f"Lỗi khi xử lý tác vụ {self.name} %s", job["id"])
            self._later(job, 60)
            now = self.db.get_job(job["id"])
            if now["status"] in ACTIVE and not now["submitted_at"]:
                self._end(now, "failed", "Lỗi nội bộ của Studio trước khi gửi. Chưa mất tiền.", "none")

    def _is_due(self, job: dict) -> bool:
        return time.time() >= self._due.get(job["id"], 0)

    def _later(self, job: dict, seconds: float) -> None:
        self._due[job["id"]] = time.time() + seconds * self.time_scale

    def _save(self, job: dict, **changes) -> None:
        """Ghi thêm vào cột cloud, giữ các phần khác."""
        columns = {k: changes.pop(k) for k in list(changes) if k in ("status", "stage", "stage_key", "progress", "submitted_at", "provider_job_id")}
        job["cloud"] = {**job["cloud"], **changes}
        job.update(columns)
        self.db.update_job(job["id"], cloud=job["cloud"], **columns)

    def _end(self, job: dict, status: str, error: str | None, charge: str, **changes) -> None:
        cloud = {**job["cloud"], "charge": {**(job["cloud"].get("charge") or {}), "state": charge}}
        self._due.pop(job["id"], None)
        self._tries.pop(job["id"], None)
        self.studio._finish(job, status, error, cloud=cloud, **changes)

    # --- Gửi -------------------------------------------------------------------------------------------

    @staticmethod
    def _too_busy(exc: BaseException | None) -> bool:
        """429 vì gửi nhiều quá. Hết hạn mức (quota) cũng là 429 nhưng chờ không giải quyết được."""
        return isinstance(exc, ApiError) and exc.status == 429 and "quota" not in str(exc.code).lower()

    def _queue_again(self, job: dict) -> None:
        """Nhà cung cấp từ chối rõ ràng nên chưa có video nào và chưa mất tiền: xếp lại hàng, không báo lỗi cho khách."""
        now = time.time()
        since = job["cloud"].get("busy_since") or now
        if now - since > BUSY_LIMIT * self.time_scale:
            self._end(job, "failed", f"{self.name} báo quá tải suốt nhiều giờ nên Studio ngừng chờ. Chưa mất tiền.", "none", submitted_at=None)
            return
        self._rejects += 1
        self._cap = max(1, sum(bool(j["provider_job_id"]) for j in self.jobs() if j["id"] != job["id"]))
        self._rejected_at, self._hold = now, now + BUSY_WAIT[min(self._rejects, len(BUSY_WAIT)) - 1] * self.time_scale
        log.warning(f"{self.name} báo quá tải, gửi tối đa %s video cùng lúc và xếp lại video %s", self._cap, job["id"])
        self._save(job, status="waiting", submitted_at=None, stage=f"{self.name} đang bận, chờ tới lượt", stage_key=None, progress=0,
                   busy_since=since, charge={"state": "none"})

    def _submit(self, job: dict) -> None:
        p, request = self.provider, self.studio._request(job)
        self._save(job, status="processing", stage="Đang kiểm tra giá và số dư", stage_key="submitting", progress=None)
        try:
            found = self.preflight(job["duration"])
            self._gates(job, found["cost_usd"])
            p.check(request)
            key, urls = p.key(), {}
            for kind, files in p.references(request).items():
                urls[kind] = []
                for path in files:
                    media_kind, content_type, _ = MEDIA[path.suffix]
                    self._save(job, stage=f"Đang chuẩn bị file tham chiếu cho {self.name}")
                    urls[kind].append(p.client.upload(key, media_kind, content_type, path))
        except PROBLEMS as exc:
            message = str(exc) if isinstance(exc, ProviderError) else f"Chưa gửi được file tham chiếu, chưa mất tiền. {self.provider.explain(exc)[1]}"
            with self.studio._step_lock:
                if self.db.get_job(job["id"])["status"] in ACTIVE:
                    if self._too_busy(exc) or self._too_busy(exc.__context__):  # 429 lúc hỏi giá, số dư hay tải ảnh lên
                        self._queue_again(job)
                    else:
                        self._end(job, "failed", message, "none")
            return
        with self.studio._step_lock:  # từ đây không huỷ được nữa
            now = self.db.get_job(job["id"])
            if now["status"] not in ACTIVE or self.db.settings()["queue_paused"]:
                if now["status"] in ACTIVE:
                    self._save(job, status="waiting", stage=None, stage_key=None, progress=0)
                return
            try:
                self._gates(job, found["cost_usd"])
            except PROBLEMS as exc:
                self._end(job, "failed", str(exc), "none")
                return
            self._save(
                job, submitted_at=time.time(), stage="Đang gửi yêu cầu", model=MODEL, idempotency_key=job["id"], key_id=p.key_id(),
                payload=p.payload(request, urls), attempts=0, estimate_usd=found["cost_usd"],
                price={k: found[k] for k in ("usd_per_second", "revision", "price_state", "price_checked_at")},
                balance_before=found["balance"], charge={"state": "unknown"})
        self._send(job, key)

    def _gates(self, job: dict, cost: float) -> None:
        self.studio.manager.for_new_job(self.id)
        agreed = job["confirmed_cost_usd"]
        if agreed is None or cost > agreed + 1e-9:
            raise CostNotConfirmed(f"Giá đã đổi thành {cost:.5f} USD, cao hơn mức bạn đồng ý. Chưa gửi gì và chưa mất tiền.")
        self.check_rules(job, cost)

    def _send(self, job: dict, key: str) -> None:
        """POST duy nhất làm mất tiền. Gửi lại cũng qua đây, với nội dung và mã y hệt."""
        first = job["cloud"]["attempts"] == 0
        self._save(job, attempts=job["cloud"]["attempts"] + 1, sent_at=time.time())
        try:
            data, trace = self.provider.client.create_video(key, job["cloud"]["payload"], job["cloud"]["idempotency_key"])
        except NetworkProblem as exc:
            if first and not exc.sent:
                self._end(job, "failed", f"{exc} Yêu cầu chưa được gửi và chưa mất tiền.", "none", submitted_at=None)
                return
            self._uncertain(job, str(exc))
            return
        except ApiError as exc:
            self.provider.note_problem(exc) if exc.status in (401, 403) else None
            if first and self._too_busy(exc):
                self._queue_again(job)
                return
            if first and exc.status in REJECTED:
                self._save(job, trace_id=exc.trace_id, remote_error=exc.code)
                self._end(job, "failed", f"{self.provider.explain(exc)[1]} {self.name} không nhận yêu cầu nên không tính tiền.", "none")
                return
            if exc.status == 409:
                self._end(job, "failed", f"{self.name} báo mã chống trùng đã thuộc về yêu cầu khác. Studio không gửi lại. Hãy xem mục Requests trên {self.name}.", "unknown")
                return
            self._uncertain(job, self.provider.explain(exc)[1])
            return
        request_id = data.get("request_id")
        if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
            self._uncertain(job, f"{self.name} trả lời nhưng không kèm request_id.")
            return
        self._rejects = 0
        self._save(job, provider_job_id=request_id, trace_id=trace, uncertain=None, charge={"state": "held"}, accepted_at=time.time(),
                   stage=f"{self.name} đã nhận, đang chờ", stage_key="pending")
        self._read_held(job)
        self._later(job, self.poll_seconds)

    def _read_held(self, job: dict) -> None:
        try:  # đọc một lần để biết số tiền đang bị giữ
            after = self.provider.refresh_balance(0)
            self._save(job, held_usd=round(max(0, after["held"] - job["cloud"]["balance_before"]["held"]), 8))
        except PROBLEMS:
            pass

    def _uncertain(self, job: dict, reason: str) -> None:
        tries = job["cloud"]["attempts"]
        self._save(job, uncertain=reason, stage=f"Chưa rõ {self.name} đã nhận chưa, sẽ hỏi lại bằng đúng yêu cầu cũ (không tạo trùng)")
        self._later(job, RESEND_WAIT[min(tries - 1, len(RESEND_WAIT) - 1)])

    def _resend(self, job: dict) -> None:
        if time.time() - job["submitted_at"] > RESEND_WINDOW:
            self._end(job, "failed", f"Không xác nhận được {self.name} đã nhận yêu cầu hay chưa. Studio đã ngừng hỏi để tránh tạo trùng. "
                      f"Hãy xem mục Requests trên {self.name} trước khi tạo lại.", "unknown")
            return
        try:
            key = self.provider.key()
            same = self.provider.key_id() == job["cloud"]["key_id"]
        except PROBLEMS:
            same = False
        if not same:
            self._save(job, stage="Cần đúng API Key đã dùng lúc gửi để hỏi lại. Nhập lại key đó trong Cài đặt.")
            self._later(job, 30)
            return
        self._send(job, key)

    # --- Theo dõi và tải về ---------------------------------------------------------------------------------

    def _wait(self, job: dict, exc) -> None:
        """Lỗi tạm thời khi hỏi trạng thái: giữ nguyên tác vụ, thử lại chậm dần."""
        tries = self._tries[job["id"]] = self._tries.get(job["id"], 0) + 1
        text = self.provider.explain(exc)[1] if not isinstance(exc, ProviderError) else str(exc)
        self._save(job, stage=f"Chưa hỏi được trạng thái, sẽ thử lại. {text}")
        self._later(job, max(min(self.poll_seconds * tries, 60), getattr(exc, "retry_after", None) or 0))

    def _poll(self, job: dict) -> None:
        self._later(job, self.poll_seconds)
        try:
            data = self.provider.client.video(self.provider.key(), job["provider_job_id"])
        except PROBLEMS as exc:
            if getattr(exc, "status", None) == 404 and (time.time() - job["submitted_at"] > KEEP_DAYS * 86400 or (
                    self._tries.get(job["id"], 0) >= 5 and self._same_key(job))):
                self._end(job, "failed", f"{self.name} không còn tìm thấy video này.", "unknown")
                return
            self._wait(job, exc)
            return
        self._tries.pop(job["id"], None)
        status = data.get("status")
        if status == "done":
            self._collect(job, data)
        elif status in ("failed", "expired"):
            error = data.get("error")
            text = str((error.get("message") or error.get("code")) if isinstance(error, dict) else error or "").strip()[:300]
            self._save(job, remote_status=status, remote_error=text)
            self._end(job, "failed", f"{self.name} báo {'video hết hạn' if status == 'expired' else 'không tạo được video'}{': ' + text if text else ''}. "
                      "Theo tài liệu, video hỏng không bị tính tiền; Studio đang đối chiếu số dư.", "pending", metadata=self._facts(job))
        elif status == "pending":
            progress, left = number(data.get("progress")), number(data.get("estimated_seconds_remaining"))
            started = bool(progress)
            text = f"{self.name} đang tạo video" if started else f"{self.name} đã nhận, đang chờ"
            if left is not None:
                text += f", còn khoảng {max(1, round(left))} giây"
            self._save(job, remote_status=status, stage=text, stage_key="generating" if started else "pending",
                       progress=None if progress is None else max(0, min(99, int(progress))))
        else:
            self._save(job, stage=f"{self.name} trả về trạng thái lạ, sẽ hỏi lại.")

    def _same_key(self, job: dict) -> bool:
        try:
            return self.provider.key_id() == job["cloud"].get("key_id")
        except PROBLEMS:
            return False

    def _facts(self, job: dict) -> dict:
        return {"model": MODEL_NAME, "render_seconds": round(time.time() - job["submitted_at"], 1)}

    def _collect(self, job: dict, data: dict) -> None:
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        # Thời gian tạo tính tới lúc ArgoLink báo xong, không tính lúc tải lại.
        done_at = job["cloud"].get("done_at") or time.time()
        self._save(job, remote_status="done", done_at=done_at, billed_seconds=number(usage.get("billed_seconds")),
                   output_seconds=number(usage.get("output_seconds")), stage="Đang tải MP4 về máy", stage_key="downloading", progress=None)
        final = self.studio.paths.videos / f"{job['id']}.mp4"
        partial, thumb = final.with_suffix(".part"), self.studio.paths.thumbs / f"{job['id']}.jpg"
        downloads = job["cloud"].get("downloads", 0) + 1
        self._save(job, downloads=downloads)
        try:
            size = self.provider.client.download(self.provider.key(), job["provider_job_id"], partial)
            self._save(job, stage="Đang kiểm tra hình và tiếng", stage_key="validating")
            found = media_check.inspect(partial, thumb)
        except (*PROBLEMS, media_check.BadVideo, OSError) as exc:
            partial.unlink(missing_ok=True)
            text = str(exc) if isinstance(exc, (media_check.BadVideo, OSError, ProviderError)) else self.provider.explain(exc)[1]
            if downloads % MAX_DOWNLOADS == 0:
                self._end(job, "failed", f"{self.name} đã tạo xong nhưng chưa tải được video. {text} {self.kept}: "
                          "bấm Tải lại video, không mất thêm tiền.", "pending", metadata=self._facts(job))
                return
            self._save(job, stage=f"Chưa tải được video, sẽ thử lại. {text}", stage_key="downloading")
            self._later(job, min(self.poll_seconds * downloads, 60))
            return
        self._save(job, stage="Đang lưu vào thư viện", stage_key="saving")
        os.replace(partial, final)
        video, sound = found["video"], found["audio"]
        wanted = job["cloud"]["payload"].get("generate_audio")  # None: nhà cung cấp không cho chọn
        audio = {"requested": wanted, "present": sound is not None, "checked": found["decoded"], **(sound or {})}
        audio["state"] = ("absent" if wanted is None and sound is None else "off" if wanted is False and sound is None else "unexpected" if wanted is False else "missing" if sound is None
                          else "unchecked" if not found["decoded"] else "silent" if (sound["peak_db"] is None or sound["peak_db"] < media_check.SILENT_DB) else "ok")
        warnings = [found["note"]] if found["note"] else []
        if audio["state"] == "missing":
            warnings.append(f"Bạn đã bật âm thanh nhưng file {self.name} trả về không có đường tiếng. Video vẫn được giữ.")
        if audio["state"] == "silent":
            warnings.append("File có đường tiếng nhưng gần như im lặng.")
        if video and min(video["width"], video["height"]) != 720:
            warnings.append(f"Video có cỡ {video['width']}×{video['height']}, khác 720p như tài liệu.")
        if video and video["seconds"] and abs(video["seconds"] - job["duration"]) > 0.6:
            warnings.append(f"Video dài {video['seconds']:.1f} giây, khác {job['duration']} giây đã đặt.")
        metadata = {**self._facts(job), "render_seconds": round(done_at - job["submitted_at"], 1), "audio": sound is not None, "bytes": size}
        if video:
            metadata |= {"width": video["width"], "height": video["height"], "fps": video["fps"], "frames": video["frames"],
                         "video_seconds": video["seconds"] or job["duration"], "codec": video["codec"]}
        self._save(job, audio=audio, warnings=warnings, decoded=found["decoded"])
        self._end(job, "completed", None, "pending", progress=100, video_path=f"videos/{final.name}", metadata=metadata)

    def follow_again(self, job_id: str) -> dict | None:
        """Hỏi và tải lại một video đã có request_id. Chỉ đọc, không tạo video mới."""
        with self.studio._step_lock:
            job = self.db.get_job(job_id)
            if job is None or job["provider"] != self.id or job["deleted_at"]:
                return None
            if job["status"] not in ("failed", "cancelled") or not job["provider_job_id"] or job["cloud"].get("remote_status") in ("failed", "expired"):
                raise ProviderError(f"Video này không có gì để tải lại từ {self.name}.")
            self._save(job, charge={"state": "held"}, stage=f"Đang hỏi lại {self.name}", stage_key="pending", status="processing", progress=None)
            self.db.update_job(job_id, error=None, finished_at=None)
            self._due.pop(job_id, None)
        self.wake()
        return self.db.get_job(job_id)

    # --- Đối chiếu tiền -----------------------------------------------------------------------------------------

    def _settle(self, job: dict) -> None:
        """So tiền ví trước và sau. Chỉ ghi "đã xác nhận" khi hai cách tính khớp nhau."""
        c = job["cloud"]
        tries = self._tries.get(job["id"], 0)
        billed = 0.0 if c.get("remote_status") in ("failed", "expired") else (
            round(c["billed_seconds"] * c["price"]["usd_per_second"], 8) if c.get("billed_seconds") is not None else None)
        charge = {"state": "pending", "billed_usd": billed}
        overlapped = self._overlapped(self.db.get_job(job["id"]))
        final = tries >= len(SETTLE_WAIT) - 1 or overlapped  # chồng nhau thì chờ thêm cũng không khớp được
        try:
            after = self.provider.refresh_balance(0)
            charge |= {"wallet_usd": round(c["balance_before"]["total"] - after["total"], 8), "balance_after": after}
        except PROBLEMS as exc:
            charge["note"] = self.provider.explain(exc)[1] if not isinstance(exc, ProviderError) else str(exc)
        wallet = charge.get("wallet_usd")
        held = max(0.0, charge["balance_after"]["held"] - c["balance_before"]["held"]) if wallet is not None else 0.0
        if wallet is not None and billed is not None and abs(wallet - billed) < 1e-6 and held < 1e-6:
            charge["state"] = "released" if billed == 0 else "confirmed"
        elif final:
            charge["state"] = "unmatched"
            charge["note"] = charge.get("note") or (f"Nhiều video chạy cùng lúc nên không tách riêng được số dư ví. Tiền tính theo số giây {self.name} báo." if overlapped and billed is not None else
                                                    f"Số dư ví thay đổi khác với số giây {self.name} báo tính tiền. Có thể ví còn được dùng hoặc nạp ở nơi khác trong lúc này."
                                                    if billed is not None else f"{self.name} không gửi số giây tính tiền, nên chỉ có thể suy ra từ số dư ví.")
        self._tries[job["id"]] = tries + 1
        if charge["state"] == "pending":
            self._later(job, SETTLE_WAIT[min(tries + 1, len(SETTLE_WAIT) - 1)])
        else:
            self._due.pop(job["id"], None)
            self._tries.pop(job["id"], None)
        self.db.update_job(job["id"], cloud={**c, "charge": charge}, charged_cost_usd=billed or 0)
        job["cloud"] = {**c, "charge": charge}
        self.studio.accounts.sweep()


class ApiMaxRunner(CloudRunner):
    """APIMax, khách thấy tên là Muse 2.0 Flash. Không có mã chống trùng nên mỗi tác vụ chỉ gửi yêu cầu tạo đúng một lần."""
    kept = "APIMax không nói giữ video bao lâu, nên làm sớm"

    def test_state(self) -> dict:
        return {"on": False, "used": False, "passed": True, "limit_usd": None, "job_id": None}

    def check_rules(self, job: dict, cost: float) -> None:
        gift = (job.get("options") or {}).get("gift")  # lượt tặng luôn được dùng nguồn này, kể cả khi chưa mở bán
        if job.get("user_id") and not gift and not self.db.settings()["lite_open"] and not job.get("submitted_at"):
            raise ProviderError("Nguồn này đang thử, chưa mở cho khách.")
        super().check_rules(job, cost)

    def preflight(self, duration: int) -> dict:
        try:
            balance = self.provider.refresh_balance(5)
        except (ApiError, NetworkProblem, CredentialError) as exc:
            raise ProviderError(f"Chưa tạo được video, chưa mất tiền. {self.provider.explain(exc)[1]}") from None
        if self.provider.empty():
            raise ProviderError("Số dư APIMax đã hết. Chưa gửi gì và chưa mất tiền.")
        price, cost = self.provider.price, self.provider.estimate_cost(duration)
        if balance["available"] < cost:  # video thật đầu tiên bị trừ đúng 0,00214 credit mỗi giây, nên coi 1 credit là 1 USD
            raise ProviderError(f"Số dư APIMax còn {balance['available']:.4f} credit, không đủ cho {cost:.5f}. Chưa gửi gì và chưa mất tiền.")
        return {"cost_usd": cost, "usd_per_second": price.usd_per_second, "price_state": "listed",
                "revision": price.revision, "price_checked_at": None, "balance": balance}

    def _read_held(self, job: dict) -> None:
        """APIMax không báo số tiền đang giữ."""

    def _uncertain(self, job: dict, reason: str) -> None:
        self._save(job, uncertain=reason)
        self._end(job, "failed", f"Chưa rõ APIMax đã nhận yêu cầu hay chưa. {reason} Studio không gửi lại để tránh trả tiền hai lần. "
                  "Hãy xem lịch sử trên trang APIMax trước khi tạo lại.", "unknown")

    def _resend(self, job: dict) -> None:
        self._uncertain(job, "Studio bị tắt đúng lúc đang gửi.")

    def _settle(self, job: dict) -> None:
        """APIMax không báo số tiền của từng video, nên chỉ ghi số ước tính và số credit đã giảm."""
        c, tries = job["cloud"], self._tries.get(job["id"], 0)
        failed, overlapped = c.get("remote_status") == "failed", self._overlapped(self.db.get_job(job["id"]))
        charge = {"state": "pending"}
        try:
            after = self.provider.refresh_balance(0)
            charge |= {"balance_after": after} | ({} if overlapped else {"wallet_credits": round(c["balance_before"]["total"] - after["total"], 8)})
        except PROBLEMS as exc:
            charge["note"] = self.provider.explain(exc)[1] if not isinstance(exc, ProviderError) else str(exc)
        spent = charge.get("wallet_credits")
        final = tries >= len(SETTLE_WAIT) - 1 or (overlapped and "balance_after" in charge)
        if failed:
            charge["billed_usd"] = 0.0
            if spent is not None and spent < 1e-6:
                charge["state"] = "released"
            elif final:
                charge |= {"state": "estimated", "note": charge.get("note") or ("Có video khác chạy cùng lúc nên không đối chiếu riêng được. Theo tài liệu, video hỏng không bị trừ tiền." if overlapped else "Video hỏng nhưng số credit chưa về như cũ. Hãy xem lịch sử trên trang APIMax.")}
        else:
            charge["billed_usd"] = self.provider.estimate_cost(c["billed_seconds"] if c.get("billed_seconds") is not None else job["duration"])
            # Đọc vài lần vì ví có thể được tính lại sau khi video xong.
            if final or (spent is not None and tries >= 2):
                charge["state"] = "estimated"
        self._tries[job["id"]] = tries + 1
        if charge["state"] == "pending":
            self._later(job, SETTLE_WAIT[tries + 1])
        else:
            self._due.pop(job["id"], None)
            self._tries.pop(job["id"], None)
        self.db.update_job(job["id"], cloud={**c, "charge": charge}, charged_cost_usd=charge["billed_usd"])
        self.studio.accounts.sweep()  # video hỏng thì token về ví ngay


def public(cloud: dict) -> dict | None:
    """Phần được gửi ra giao diện. Không có payload (chứa địa chỉ file) và không có mã nhận dạng key."""
    if not cloud:
        return None
    keep = ("model", "idempotency_key", "attempts", "price", "estimate_usd", "held_usd", "uncertain", "trace_id", "remote_status", "remote_error",
            "billed_seconds", "downloads", "audio", "warnings", "decoded", "charge", "balance_before", "accepted_at", "done_at")
    return {k: cloud[k] for k in keep if k in cloud}
