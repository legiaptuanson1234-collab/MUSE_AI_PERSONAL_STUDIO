"""Bảng quy trình và mẫu quy trình: mỗi cái là một file JSON trong storage/flows. Của khách nằm ở thư mục con riêng của từng người.

/api/flows nằm ngoài /api/my nên chỉ chủ mở được; khách dùng /api/my/flows. Mở hay lưu không tạo video nào.
Bảng đang làm (draft) được trang tự lưu, giữ cả mã video đã tạo; mẫu thì không có video.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from fastapi import Path as InPath
from pydantic import BaseModel, ConfigDict, Field

MAX_BYTES, MAX_FLOWS = 1_000_000, 200
FlowId = Annotated[str, InPath(pattern=r"^[0-9a-f]{32}$")]


class Graph(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nodes: Annotated[list[dict], Field(min_length=1, max_length=200)]
    wires: Annotated[list[dict], Field(max_length=1000)]
    view: dict


class FlowIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Annotated[str, Field(min_length=1, max_length=80)]
    graph: Graph
    draft: bool = False


class FlowEdit(BaseModel):
    """Đổi tên, hoặc thay nội dung bằng bảng đang mở. Phần không gửi thì giữ nguyên.
    base là updated_at của bản mà người gửi đang sửa: có bản mới hơn thì từ chối, để hai nơi cùng mở không ghi đè nhau."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    graph: Graph | None = None
    base: float | None = None


def router(folder_of: Callable[[Request], Path], prefix: str = "/api/flows", most: int = MAX_FLOWS, max_bytes: int = MAX_BYTES) -> APIRouter:
    """folder_of trả về thư mục của người đang gọi, nên không ai chạm được mẫu của người khác."""
    api = APIRouter(prefix=prefix)
    writing = threading.Lock()

    def read(path: Path) -> dict | None:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def load(folder: Path, flow_id: str) -> dict:
        if (flow := read(folder / f"{flow_id}.json")) is None:
            raise HTTPException(404, "Không tìm thấy mẫu quy trình này.")
        return flow

    def save(folder: Path, flow: dict) -> dict:
        data = json.dumps(flow, ensure_ascii=False).encode()
        if len(data) > max_bytes:
            raise HTTPException(413, "Bảng này quá lớn để lưu thành mẫu.")
        folder.mkdir(parents=True, exist_ok=True)
        temporary = folder / f"{uuid.uuid4().hex}.tmp"
        temporary.write_bytes(data)
        os.replace(temporary, folder / f"{flow['id']}.json")  # ghi xong mới thay, mất điện giữa chừng không hỏng mẫu cũ
        return brief(flow)

    def brief(flow: dict) -> dict:
        return {"id": flow["id"], "name": flow["name"], "updated_at": flow["updated_at"], "draft": flow.get("draft", False),
                "scenes": sum(n.get("type") == "video" for n in flow["graph"]["nodes"])}

    @api.get("")
    def flows(request: Request):
        return sorted((brief(f) for p in folder_of(request).glob("*.json") if (f := read(p))), key=lambda f: -f["updated_at"])

    @api.get("/{flow_id}")
    def flow(request: Request, flow_id: FlowId):
        return load(folder_of(request), flow_id)

    @api.post("", status_code=201)
    def add(request: Request, body: FlowIn):
        folder = folder_of(request)
        with writing:
            if sum((read(p) or {}).get("draft", False) == body.draft for p in folder.glob("*.json")) >= most:
                raise HTTPException(409, f"Đã có {most} bảng. Hãy xoá bớt bảng cũ." if body.draft else f"Đã có {most} mẫu. Hãy xoá bớt mẫu cũ.")
            now = time.time()
            return save(folder, {"id": uuid.uuid4().hex, **body.model_dump(), "created_at": now, "updated_at": now})

    @api.put("/{flow_id}")
    def edit(request: Request, flow_id: FlowId, body: FlowEdit):
        folder = folder_of(request)
        with writing:
            old = load(folder, flow_id)
            if body.base is not None and body.base != old["updated_at"]:
                raise HTTPException(409, "Bảng này vừa được sửa ở nơi khác.")
            return save(folder, {**old, **body.model_dump(exclude_none=True, exclude={"base"}), "updated_at": time.time()})

    @api.delete("/{flow_id}")
    def delete(request: Request, flow_id: FlowId):
        folder = folder_of(request)
        load(folder, flow_id)
        (folder / f"{flow_id}.json").unlink(missing_ok=True)
        return {"deleted": flow_id}

    return api
