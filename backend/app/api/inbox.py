"""Inbox (rules that need me) and notifications (bell, mark read, simulated email preview)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.rules import RuleSummaryOut
from app.auth.deps import CurrentUser
from app.db.models import Notification, Rule, RuleReview
from app.db.repo import to_person
from app.db.session import get_session
from app.db.settings import get_expiring_window_days
from app.domain.notifications import render_email
from app.errors import NotFound
from app.services.rules_view import load_rule_context, summary

router = APIRouter(prefix="/api", tags=["inbox"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


class NotificationOut(BaseModel):
    id: str
    rule_id: str | None
    rule_title: str | None
    kind: str
    message: str
    created_on: date
    is_read: bool


class NotificationListOut(BaseModel):
    items: list[NotificationOut]
    unread: int


class EmailPreviewOut(BaseModel):
    to_name: str
    to_email: str
    subject: str
    preheader: str
    heading: str
    body: list[str]
    cta_label: str
    cta_path: str
    footer: str
    sent_on: date
    simulated: bool = True


class InboxOut(BaseModel):
    my_rules: list[RuleSummaryOut]
    pending_reviews: list[str]
    orphans: list[RuleSummaryOut]
    escalations: list[RuleSummaryOut]
    can_manage_orphans: bool
    notifications: NotificationListOut


async def _notifications(session: AsyncSession, user_id: str, limit: int) -> NotificationListOut:
    rows = (
        await session.execute(
            select(Notification, Rule.title)
            .outerjoin(Rule, Rule.id == Notification.rule_id)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_on.desc(), Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
        )
    ).all()
    unread = int(
        await session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        )
        or 0
    )
    return NotificationListOut(
        items=[
            NotificationOut(
                id=n.id,
                rule_id=n.rule_id,
                rule_title=title,
                kind=n.kind,
                message=n.message,
                created_on=n.created_on,
                is_read=n.is_read,
            )
            for n, title in rows
        ],
        unread=unread,
    )


@router.get("/notifications", response_model=NotificationListOut, summary="My notifications (bell)")
async def list_notifications(
    ctx: CurrentUser, session: SessionDep, limit: Annotated[int, Query(ge=1, le=200)] = 30
) -> NotificationListOut:
    return await _notifications(session, ctx.user.id, limit)


@router.post("/notifications/{notification_id}/read", response_model=NotificationListOut, summary="Mark one as read")
async def mark_read(notification_id: str, ctx: CurrentUser, session: SessionDep) -> NotificationListOut:
    async with session.begin():
        result = await session.execute(
            update(Notification)
            .where(Notification.id == notification_id, Notification.user_id == ctx.user.id)
            .values(is_read=True)
        )
        if getattr(result, "rowcount", 0) == 0:
            raise NotFound("Notification not found.")
    return await _notifications(session, ctx.user.id, 30)


@router.post("/notifications/read-all", response_model=NotificationListOut, summary="Mark all as read")
async def mark_all_read(ctx: CurrentUser, session: SessionDep) -> NotificationListOut:
    async with session.begin():
        await session.execute(
            update(Notification)
            .where(Notification.user_id == ctx.user.id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
    return await _notifications(session, ctx.user.id, 30)


@router.get(
    "/notifications/{notification_id}/email",
    response_model=EmailPreviewOut,
    summary="Simulated email preview (never sent)",
)
async def email_preview(notification_id: str, ctx: CurrentUser, session: SessionDep) -> EmailPreviewOut:
    n = await session.scalar(
        select(Notification).where(Notification.id == notification_id, Notification.user_id == ctx.user.id)
    )
    if n is None:
        raise NotFound("Notification not found.")
    rule = await session.get(Rule, n.rule_id) if n.rule_id else None
    email = render_email(
        kind=n.kind,
        message=n.message,
        rule_id=n.rule_id,
        rule_title=rule.title if rule else None,
        recipient=to_person(ctx.user),
        email=ctx.user.email,
    )
    return EmailPreviewOut(**email.__dict__, sent_on=n.created_on)


@router.get("/inbox", response_model=InboxOut, summary="Rules that need me, orphans, escalations, notifications")
async def inbox(ctx: CurrentUser, session: SessionDep) -> InboxOut:
    rc = await load_rule_context(session)
    window = await get_expiring_window_days(session)
    me = to_person(ctx.user)
    pending = set(
        (
            await session.scalars(
                select(RuleReview.rule_id).where(RuleReview.decision == "pending", RuleReview.reviewer_id == me.id)
            )
        ).all()
    )
    views = [summary(rc, r) for r in rc.rules]
    mine = [
        v
        for v in views
        if v["accountable"]["id"] == me.id
        and v["status"] == "active"
        and (v["days_left"] <= window or v["id"] in pending)
    ]
    can_manage = me.is_admin or (me.role == "owner" and me.is_chief_actuary)
    orphans = [v for v in views if v["is_orphan"] and v["is_enforced"]] if can_manage else []
    escalations = [v for v in views if v["status"] == "escalated"] if can_manage else []
    return InboxOut(
        my_rules=[RuleSummaryOut(**v) for v in sorted(mine, key=lambda v: v["days_left"])],
        pending_reviews=sorted(pending),
        orphans=[RuleSummaryOut(**v) for v in orphans],
        escalations=[RuleSummaryOut(**v) for v in escalations],
        can_manage_orphans=can_manage,
        notifications=await _notifications(session, me.id, 100),
    )
