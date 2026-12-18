"""AI endpoints. AI advises: nothing here changes a rule's status. Rule Finder imports only what a human confirmed."""

from __future__ import annotations

import io
import re
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import features
from app.ai.chat import SUGGESTED_QUESTIONS, ask
from app.ai.client import ai_enabled, ensure_ai
from app.ai.rag import embed_document
from app.auth.deps import AuthContext, CurrentUser, OwnerOrAdmin
from app.config import Settings, get_settings
from app.db.models import ChatMessage, ChatSession, Document, DocumentChunk, Rule, RuleHistory, User
from app.db.repo import add_notifications, new_id, to_person
from app.db.session import get_session
from app.db.settings import get_today
from app.domain.lifecycle import LifecycleError, RuleDraft, can_decide, validate_new_rule
from app.domain.types import NotificationDraft
from app.errors import Forbidden, NotFound, UnprocessableRule

router = APIRouter(prefix="/api", tags=["ai"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class AiStatusOut(BaseModel):
    enabled: bool
    documents: int
    embedded_chunks: int


@router.get("/ai/status", response_model=AiStatusOut, summary="Is AI configured? How much is embedded?")
async def ai_status(_: CurrentUser, session: SessionDep) -> AiStatusOut:
    return AiStatusOut(
        enabled=ai_enabled(),
        documents=int(await session.scalar(select(func.count()).select_from(Document)) or 0),
        embedded_chunks=int(
            await session.scalar(
                select(func.count()).select_from(DocumentChunk).where(DocumentChunk.embedding.is_not(None))
            )
            or 0
        ),
    )


# ---------------------------------------------------------------- documents (citation chips)
class DocumentOut(BaseModel):
    id: str
    title: str
    doc_type: str
    doc_date: date | None
    author_name: str | None
    body: str


@router.get("/documents/{doc_id}", response_model=DocumentOut, summary="A source document")
async def get_document(doc_id: str, _: CurrentUser, session: SessionDep) -> DocumentOut:
    doc = await session.get(Document, doc_id.upper())
    if doc is None:
        raise NotFound(f"Document {doc_id} does not exist.")
    author = await session.get(User, doc.author_id) if doc.author_id else None
    return DocumentOut(
        id=doc.id,
        title=doc.title,
        doc_type=doc.doc_type,
        doc_date=doc.doc_date,
        author_name=author.name if author else None,
        body=doc.body,
    )


# ---------------------------------------------------------------- Rule Finder
class RuleCandidateOut(BaseModel):
    title: str
    description: str
    rule_type: str
    tier: Literal["critical", "standard", "light"]
    effect_type: str
    effect_value: float | None
    scope: dict[str, Any]
    unknown_scope_keys: list[str]
    original_reason: str
    suggested_owner_role: str
    suggested_owner_id: str | None
    review_period_months: int
    suggested_expiry: date
    evidence_quote: str
    confidence: float


class RuleFinderOut(BaseModel):
    document_title: str
    document_body: str
    candidates: list[RuleCandidateOut]


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()


def _title_from(text: str, fallback: str) -> str:
    for line in text.splitlines():
        line = line.strip().strip("#").strip()
        if 6 <= len(line) <= 160:
            return line
    return fallback


@router.post(
    "/ai/rule-finder", response_model=RuleFinderOut, summary="Extract candidate rules from a memo (owner/admin)"
)
async def rule_finder(
    ctx: OwnerOrAdmin,
    session: SessionDep,
    settings: SettingsDep,
    text: Annotated[str | None, Form(max_length=40_000)] = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> RuleFinderOut:
    ensure_ai()
    title_fallback = "Pasted memo"
    body = (text or "").strip()
    if file is not None and file.filename:
        name = file.filename.lower()
        if not name.endswith((".txt", ".md", ".pdf")):
            raise UnprocessableRule("Upload a .txt, .md or .pdf file.")
        data = await file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            raise UnprocessableRule(f"The file is larger than {settings.max_upload_bytes // (1024 * 1024)} MB.")
        try:
            body = _pdf_text(data) if name.endswith(".pdf") else data.decode("utf-8", errors="replace")
        except Exception as exc:
            raise UnprocessableRule("Could not read text from that file.") from exc
        title_fallback = re.sub(r"\.(txt|md|pdf)$", "", file.filename, flags=re.IGNORECASE)
    if len(body) < 40:
        raise UnprocessableRule("Paste or upload a memo with at least a few sentences.")
    today = await get_today(session)
    candidates = await features.find_rules(session, body, ctx.user.id, today)
    return RuleFinderOut(
        document_title=_title_from(body, title_fallback)[:200],
        document_body=body[:40_000],
        candidates=[RuleCandidateOut(**c.__dict__) for c in candidates],
    )


class RuleCreateIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=2000)
    rule_type: str = Field(max_length=40)
    tier: Literal["critical", "standard", "light"]
    effect_type: str = Field(max_length=40)
    effect_value: float | None = None
    scope: dict[str, Any]
    owner_user_id: str | None
    original_reason: str = Field(max_length=2000)
    review_period_months: int = Field(ge=1, le=24)
    expiry_date: date | None


class DocumentIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=10, max_length=40_000)


class ImportIn(BaseModel):
    document: DocumentIn
    rules: list[RuleCreateIn] = Field(min_length=1, max_length=12)


class ImportOut(BaseModel):
    document_id: str
    rule_ids: list[str]
    embedded: bool


async def _next_ids(session: AsyncSession, prefix: str, column: Any, n: int) -> list[str]:
    ids = (await session.scalars(select(column))).all()
    nums = [int(m.group(1)) for i in ids if (m := re.fullmatch(rf"{prefix}(\d+)", i))]
    start = max(nums, default=0) + 1
    return [f"{prefix}{i:02d}" for i in range(start, start + n)]


@router.post(
    "/rules/import", response_model=ImportOut, status_code=201, summary="Create the confirmed rules + store the memo"
)
async def import_rules(body: ImportIn, ctx: OwnerOrAdmin, session: SessionDep) -> ImportOut:
    async with session.begin():
        today = await get_today(session)
        owners = {u.id: u for u in (await session.scalars(select(User))).all()}
        problems = []
        for i, r in enumerate(body.rules, 1):
            owner = owners.get(r.owner_user_id or "")
            try:
                validate_new_rule(
                    RuleDraft(
                        r.title, r.owner_user_id, r.original_reason, r.expiry_date, r.review_period_months, r.tier
                    ),
                    to_person(owner) if owner else None,
                    today,
                )
            except LifecycleError as exc:
                problems.append(f"Rule {i} ({r.title}): {exc}")
        if problems:
            raise UnprocessableRule(" ".join(problems))

        [doc_id] = await _next_ids(session, "D", Document.id, 1)
        doc = Document(
            id=doc_id,
            title=body.document.title,
            doc_type="uploaded",
            author_id=ctx.user.id,
            doc_date=today,
            body=body.document.body,
            is_seed=False,
        )
        session.add(doc)
        rule_ids = await _next_ids(session, "R", Rule.id, len(body.rules))
        via = f" (by {ctx.real.name} viewing as this user)" if ctx.viewing_as else ""
        for rid, r in zip(rule_ids, body.rules, strict=True):
            owner = owners[r.owner_user_id or ""]
            session.add(
                Rule(
                    id=rid,
                    title=r.title,
                    description=r.description,
                    rule_type=r.rule_type,
                    tier=r.tier,
                    effect_type=r.effect_type,
                    effect_value=r.effect_value,
                    scope=r.scope,
                    overlaps_glm_factor=None,
                    owner_user_id=owner.id,
                    owner_role=owner.persona,
                    original_reason=r.original_reason,
                    source_document_id=doc_id,
                    created_on=today,
                    expiry_date=r.expiry_date,
                    review_period_months=r.review_period_months,
                    status="active",
                    imported_on=today,
                    is_seed=False,
                )
            )
            await session.flush()
            session.add(
                RuleHistory(
                    id=new_id("H"),
                    rule_id=rid,
                    event="imported",
                    actor_id=ctx.user.id,
                    event_date=today,
                    details=f"Found by Rule Finder in {doc_id} and confirmed with owner, reason and expiry.{via}",
                    is_seed=False,
                )
            )
            if owner.id != ctx.user.id:
                add_notifications(
                    session,
                    [
                        NotificationDraft(
                            owner.id,
                            rid,
                            "reassigned",
                            f'{ctx.user.name} registered {rid} "{r.title}" with you as owner. '
                            f"It expires on {r.expiry_date}.",
                            today,
                        )
                    ],
                )
    embedded = False
    if ai_enabled():
        try:
            async with session.begin():
                stored = await session.get(Document, doc_id)
                if stored is not None:
                    await embed_document(session, stored, ctx.user.id)
                    embedded = True
        except Exception:
            embedded = False  # the rules are saved; `npm run embed` can catch up later
    return ImportOut(document_id=doc_id, rule_ids=rule_ids, embedded=embedded)


# ---------------------------------------------------------------- per-rule AI
async def _ensure_decider(session: AsyncSession, ctx: AuthContext, rule_id: str) -> None:
    from app.db.repo import to_rule_state

    rule = await session.get(Rule, rule_id.upper())
    if rule is None:
        raise NotFound(f"Rule {rule_id} does not exist.")
    owner = await session.get(User, rule.owner_user_id)
    if not can_decide(to_rule_state(rule), to_person(owner) if owner else None, to_person(ctx.user)):
        raise Forbidden(f"Only the current owner of {rule.id} can use this.")
    await session.commit()


class JustificationIn(BaseModel):
    justification: str = Field(min_length=1, max_length=4000)


class JustificationOut(BaseModel):
    grade: Literal["strong", "weak", "missing_evidence"]
    reasons: list[str]
    what_would_make_it_strong: str
    cites: list[str]


@router.post(
    "/rules/{rule_id}/ai/justification-check", response_model=JustificationOut, summary="AI grades a justification"
)
async def justification_check(
    rule_id: str, body: JustificationIn, ctx: CurrentUser, session: SessionDep
) -> JustificationOut:
    await _ensure_decider(session, ctx, rule_id)
    grade = await features.check_justification(session, rule_id, body.justification, ctx.user.id)
    return JustificationOut(**grade.model_dump())


class ExplanationOut(BaseModel):
    text: str | None


@router.post(
    "/rules/{rule_id}/ai/double-charge", response_model=ExplanationOut, summary="AI explains the double charge"
)
async def double_charge_explanation(rule_id: str, ctx: CurrentUser, session: SessionDep) -> ExplanationOut:
    return ExplanationOut(text=await features.explain_double_charge(session, rule_id, ctx.user.id))


class LighterOut(BaseModel):
    proposal_title: str
    new_effect_value: float | None
    new_scope: dict[str, Any]
    unknown_scope_keys: list[str]
    rationale: str
    expected_hours_saved_per_quarter: float
    protection_kept: str
    premium_now: float = Field(description="Campus premium per year with the current rule (pricing engine)")
    premium_lighter: float
    saving_per_year: float
    tenants_affected_now: int
    tenants_affected_lighter: int


@router.post(
    "/rules/{rule_id}/ai/lighter", response_model=LighterOut, summary="AI suggests a lighter rule (money recomputed)"
)
async def lighter_rule(rule_id: str, ctx: CurrentUser, session: SessionDep) -> LighterOut:
    await _ensure_decider(session, ctx, rule_id)
    s = await features.suggest_lighter(session, rule_id, ctx.user.id)
    return LighterOut(
        proposal_title=s.suggestion.proposal_title,
        new_effect_value=s.suggestion.new_effect_value,
        new_scope=s.scope,
        unknown_scope_keys=s.unknown_scope_keys,
        rationale=s.suggestion.rationale,
        expected_hours_saved_per_quarter=s.suggestion.expected_hours_saved_per_quarter,
        protection_kept=s.suggestion.protection_kept,
        premium_now=s.premium_now,
        premium_lighter=s.premium_lighter,
        saving_per_year=s.saving_per_year,
        tenants_affected_now=s.tenants_affected_now,
        tenants_affected_lighter=s.tenants_affected_lighter,
    )


class WhatIfOut(BaseModel):
    premium_removed_per_year: float
    tenants_affected: int
    quotes_lost_with_rule_12m: int
    quotes_that_would_have_won: list[str]
    hours_per_year: float
    narrative: str | None


@router.post(
    "/rules/{rule_id}/ai/what-if",
    response_model=WhatIfOut,
    summary="What if this rule lapsed? (numbers + AI narrative)",
)
async def what_if(rule_id: str, ctx: CurrentUser, session: SessionDep) -> WhatIfOut:
    result = await features.what_if_lapse(session, rule_id, ctx.user.id, narrative=ai_enabled())
    return WhatIfOut(**result.__dict__)


# ---------------------------------------------------------------- cost report parser
class ParseIn(BaseModel):
    text: str = Field(min_length=5, max_length=4000)


class ParsedRuleOut(BaseModel):
    id: str
    title: str


class ParseOut(BaseModel):
    rules: list[ParsedRuleOut]
    hours_lost: float
    deal_value_lost: float | None
    quote_id: str | None
    tenant_name: str | None
    confidence: float
    summary: str


@router.post(
    "/ai/cost-report/parse", response_model=ParseOut, summary="Plain English → structured cost report (not saved)"
)
async def parse_report(body: ParseIn, ctx: CurrentUser, session: SessionDep) -> ParseOut:
    today = await get_today(session)
    result = await features.parse_cost_report(session, body.text, ctx.user.id, today)
    p = result.parsed
    return ParseOut(
        rules=[ParsedRuleOut(id=i, title=t) for i, t in result.rules],
        hours_lost=p.hours_lost,
        deal_value_lost=p.deal_value_lost,
        quote_id=p.quote_id,
        tenant_name=p.tenant_name,
        confidence=p.confidence,
        summary=p.summary,
    )


# ---------------------------------------------------------------- Ask Chesterton
class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None


class ChatSessionOut(BaseModel):
    id: str
    title: str | None
    created_at: Any


class CitationOut(BaseModel):
    id: str
    kind: Literal["document", "rule", "claim"]
    label: str


class ChatMessageOut(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[CitationOut]
    trace_id: str | None


@router.get("/chat/suggestions", response_model=list[str], summary="Suggested questions")
async def chat_suggestions(_: CurrentUser) -> list[str]:
    return SUGGESTED_QUESTIONS


@router.get("/chat/sessions", response_model=list[ChatSessionOut], summary="My chat sessions")
async def chat_sessions(ctx: CurrentUser, session: SessionDep) -> list[ChatSessionOut]:
    rows = (
        await session.scalars(
            select(ChatSession)
            .where(ChatSession.user_id == ctx.user.id)
            .order_by(ChatSession.created_at.desc())
            .limit(20)
        )
    ).all()
    return [ChatSessionOut(id=r.id, title=r.title, created_at=r.created_at) for r in rows]


@router.get(
    "/chat/sessions/{session_id}", response_model=list[ChatMessageOut], summary="Messages in one of my sessions"
)
async def chat_messages(session_id: str, ctx: CurrentUser, session: SessionDep) -> list[ChatMessageOut]:
    chat = await session.get(ChatSession, session_id)
    if chat is None or chat.user_id != ctx.user.id:
        raise NotFound("Chat session not found.")
    rows = (
        await session.scalars(
            select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at)
        )
    ).all()
    return [
        ChatMessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            citations=[CitationOut(**c) for c in (m.citations or [])],
            trace_id=m.trace_id,
        )
        for m in rows
    ]


@router.post("/chat", summary="Ask Chesterton (Server-Sent Events: session, delta, tool, done, error)")
async def chat(body: ChatIn, ctx: CurrentUser) -> StreamingResponse:
    ensure_ai()
    return StreamingResponse(
        ask(ctx.user.id, body.message, body.session_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
