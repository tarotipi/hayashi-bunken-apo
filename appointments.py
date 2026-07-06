"""アポ管理: APIルーター（/api/appt 配下）

Gemini APIは使わないCRUDのみの機能なので、papers側のSSE/APIキー周りとは独立。
"""

from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

import appt_db as db

router = APIRouter(prefix="/api/appt")


# ── ステークホルダー ─────────────────────────────────────────────────────
class StakeholderIn(BaseModel):
    han: str = ""
    name: str
    affiliation: str = ""
    kind: str = "org"             # org（団体・組織） | person（個人）
    attribute: str = ""           # 属性（プリセット or 自由記述）
    region: str = "domestic"      # domestic | philippines
    approach: str = "direct"      # direct | referral
    referrer: str = ""
    reason: str = ""
    contact: str = ""


class StakeholderPatch(BaseModel):
    han: Optional[str] = None
    name: Optional[str] = None
    affiliation: Optional[str] = None
    kind: Optional[str] = None
    attribute: Optional[str] = None
    region: Optional[str] = None
    approach: Optional[str] = None
    referrer: Optional[str] = None
    reason: Optional[str] = None
    contact: Optional[str] = None
    status_override: Optional[str] = None  # ""で自動判定に戻す


@router.get("/stakeholders")
def list_stakeholders():
    return db.list_stakeholders()


@router.post("/stakeholders")
def create_stakeholder(body: StakeholderIn):
    sid = db.insert_stakeholder(body.model_dump())
    return db.get_stakeholder(sid)


@router.get("/stakeholders/{sid}")
def get_stakeholder(sid: str):
    return db.get_stakeholder(sid)


@router.patch("/stakeholders/{sid}")
def patch_stakeholder(sid: str, body: StakeholderPatch):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if "status_override" in fields and fields["status_override"] == "":
        fields["status_override"] = None
    db.update_stakeholder(sid, **fields)
    return db.get_stakeholder(sid)


@router.delete("/stakeholders/{sid}")
def remove_stakeholder(sid: str):
    db.delete_stakeholder(sid)
    return {"ok": True}


# ── 接点イベント ─────────────────────────────────────────────────────────
class EventIn(BaseModel):
    type: str          # emailed | referral_asked | met
    event_date: str


@router.post("/stakeholders/{sid}/events")
def create_event(sid: str, body: EventIn):
    db.insert_event(sid, body.type, body.event_date)
    return db.get_stakeholder(sid)


@router.delete("/events/{eid}")
def remove_event(eid: str):
    db.delete_event(eid)
    return {"ok": True}


# ── 面談 ─────────────────────────────────────────────────────────────────
class MeetingIn(BaseModel):
    datetime: str
    location_type: str = "in_person"   # in_person | online
    location_detail: str = ""
    meeting_url: str = ""
    minutes: str = ""


class MeetingPatch(BaseModel):
    datetime: Optional[str] = None
    location_type: Optional[str] = None
    location_detail: Optional[str] = None
    meeting_url: Optional[str] = None
    minutes: Optional[str] = None


@router.post("/stakeholders/{sid}/meetings")
def create_meeting(sid: str, body: MeetingIn):
    db.insert_meeting(sid, body.model_dump())
    return db.get_stakeholder(sid)


@router.patch("/meetings/{mid}")
def patch_meeting(mid: str, body: MeetingPatch):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    db.update_meeting(mid, **fields)
    return {"ok": True}


@router.delete("/meetings/{mid}")
def remove_meeting(mid: str):
    db.delete_meeting(mid)
    return {"ok": True}


# ── 準備タスク ───────────────────────────────────────────────────────────
class TaskIn(BaseModel):
    label: str


class TaskPatch(BaseModel):
    label: Optional[str] = None
    done: Optional[bool] = None


@router.post("/meetings/{mid}/tasks")
def create_task(mid: str, body: TaskIn):
    db.insert_task(mid, body.label)
    return {"ok": True}


@router.patch("/tasks/{tid}")
def patch_task(tid: str, body: TaskPatch):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    db.update_task(tid, **fields)
    return {"ok": True}


@router.delete("/tasks/{tid}")
def remove_task(tid: str):
    db.delete_task(tid)
    return {"ok": True}


# ══ 班の共有リンク（文献管理・アポ管理の両ページから使う） ═══════════════
links_router = APIRouter(prefix="/api/links")


class LinkIn(BaseModel):
    han: str = ""
    label: str
    url: str


class LinkPatch(BaseModel):
    han: Optional[str] = None
    label: Optional[str] = None
    url: Optional[str] = None


@links_router.get("")
def list_links():
    return db.list_links()


@links_router.post("")
def create_link(body: LinkIn):
    db.insert_link(body.han, body.label, body.url)
    return db.list_links()


@links_router.patch("/{lid}")
def patch_link(lid: str, body: LinkPatch):
    db.update_link(lid, **body.model_dump())
    return db.list_links()


@links_router.delete("/{lid}")
def remove_link(lid: str):
    db.delete_link(lid)
    return db.list_links()
