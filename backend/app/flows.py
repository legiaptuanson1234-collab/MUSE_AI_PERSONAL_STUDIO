"""Mẫu quy trình của chủ: mỗi mẫu là một file JSON trong storage/flows, cạnh ảnh đã tải lên mà nó dùng.

Địa chỉ nằm ngoài /api/my nên chỉ chủ mở được. Mở hay lưu mẫu không tạo video nào.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException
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


class FlowEdit(BaseModel):
    """Đổi tên, hoặc thay nội dung bằng bảng đang mở. Phần không gửi thì giữ nguyên."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    graph: Graph | None = None


def router(folder: Path) -> APIRouter:
    api = APIRouter(prefix="/api/flows")

    def read(path: Path) -> dict | None:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def load(flow_id: str) -> dict:
        if (flow := read(folder / f"{flow_id}.json")) is None:
            raise HTTPException(404, "Không tìm thấy mẫu quy trình này.")
        return flow

    def save(flow: dict) -> dict:
        data = json.dumps(flow, ensure_ascii=False).encode()
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Bảng này quá lớn để lưu thành mẫu.")
        temporary = folder / f"{uuid.uuid4().hex}.tmp"
        temporary.write_bytes(data)
        os.replace(temporary, folder / f"{flow['id']}.json")  # ghi xong mới thay, mất điện giữa chừng không hỏng mẫu cũ
        return brief(flow)

    def brief(flow: dict) -> dict:
        return {"id": flow["id"], "name": flow["name"], "updated_at": flow["updated_at"],
                "scenes": sum(n.get("type") == "video" for n in flow["graph"]["nodes"])}

    @api.get("")
    def flows():
        return sorted((brief(f) for p in folder.glob("*.json") if (f := read(p))), key=lambda f: -f["updated_at"])

    @api.get("/{flow_id}")
    def flow(flow_id: FlowId):
        return load(flow_id)

    @api.post("", status_code=201)
    def add(body: FlowIn):
        if sum(1 for _ in folder.glob("*.json")) >= MAX_FLOWS:
            raise HTTPException(409, f"Đã có {MAX_FLOWS} mẫu. Hãy xoá bớt mẫu cũ.")
        now = time.time()
        return save({"id": uuid.uuid4().hex, **body.model_dump(), "created_at": now, "updated_at": now})

    @api.put("/{flow_id}")
    def edit(flow_id: FlowId, body: FlowEdit):
        return save({**load(flow_id), **body.model_dump(exclude_none=True), "updated_at": time.time()})

    @api.delete("/{flow_id}")
    def delete(flow_id: FlowId):
        load(flow_id)
        (folder / f"{flow_id}.json").unlink(missing_ok=True)
        return {"deleted": flow_id}

    return api
