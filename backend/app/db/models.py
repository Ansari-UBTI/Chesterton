"""SQLAlchemy 2.0 models mirroring `db/chesterton_neon.sql` exactly.

The database is created and seeded by that SQL file and is the source of truth.
These models are never used to create or drop tables (no `create_all`, no Alembic autogenerate).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    func,
)
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIMS = 1536


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------- people
class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text, unique=True)
    persona: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)  # staff | owner | admin
    title: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="active")  # active | left
    manager_id: Mapped[str | None] = mapped_column(Text, ForeignKey("users.id"))
    joined_on: Mapped[date | None] = mapped_column(Date)
    left_on: Mapped[date | None] = mapped_column(Date)
    is_seed: Mapped[bool] = mapped_column(Boolean, server_default="true")


class AuthIdentity(Base):
    __tablename__ = "auth_identities"

    email: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    display_name: Mapped[str | None] = mapped_column(Text)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- campus
class Building(Base):
    __tablename__ = "buildings"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    building_type: Mapped[str] = mapped_column(Text)  # office_block | mall
    floors: Mapped[int] = mapped_column(Integer)
    construction_type: Mapped[str] = mapped_column(Text)
    year_built: Mapped[int] = mapped_column(Integer)
    flood_zone: Mapped[str] = mapped_column(Text)  # low | medium | high
    has_sprinklers: Mapped[bool] = mapped_column(Boolean)
    sprinkler_last_tested: Mapped[date | None] = mapped_column(Date)
    has_basement_parking: Mapped[bool] = mapped_column(Boolean)
    ev_chargers: Mapped[int] = mapped_column(Integer, server_default="0")
    fire_noc_valid_till: Mapped[date] = mapped_column(Date)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    company_name: Mapped[str] = mapped_column(Text)
    building_id: Mapped[str] = mapped_column(Text, ForeignKey("buildings.id"))
    floor_from: Mapped[int] = mapped_column(Integer)
    floor_to: Mapped[int] = mapped_column(Integer)
    occupancy_type: Mapped[str] = mapped_column(Text)
    employees: Mapped[int] = mapped_column(Integer)
    has_server_room: Mapped[bool] = mapped_column(Boolean, server_default="false")
    has_gas_suppression: Mapped[bool] = mapped_column(Boolean, server_default="false")
    uses_lpg: Mapped[bool] = mapped_column(Boolean, server_default="false")
    declared_sum_insured: Mapped[int] = mapped_column(BigInteger)


# ---------------------------------------------------------------- pricing model
class GlmFactor(Base):
    __tablename__ = "glm_factors"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    factor: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(Text)
    relativity: Mapped[Decimal] = mapped_column(Numeric(8, 4))
    description: Mapped[str | None] = mapped_column(Text)


# ---------------------------------------------------------------- knowledge (RAG)
class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    doc_type: Mapped[str] = mapped_column(Text)
    author_id: Mapped[str | None] = mapped_column(Text, ForeignKey("users.id"))
    doc_date: Mapped[date | None] = mapped_column(Date)
    body: Mapped[str] = mapped_column(Text)
    is_seed: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(Text, primary_key=True, server_default=sa_text("gen_random_uuid()::text"))
    document_id: Mapped[str] = mapped_column(Text, ForeignKey("documents.id", ondelete="CASCADE"))
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIMS))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- rules
class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    rule_type: Mapped[str] = mapped_column(Text)
    tier: Mapped[str] = mapped_column(Text)  # critical | standard | light
    effect_type: Mapped[str] = mapped_column(Text)
    effect_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 4))
    scope: Mapped[dict[str, Any]] = mapped_column(JSONB)
    overlaps_glm_factor: Mapped[str | None] = mapped_column(Text)
    owner_user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    owner_role: Mapped[str] = mapped_column(Text)
    original_reason: Mapped[str] = mapped_column(Text)
    source_document_id: Mapped[str | None] = mapped_column(Text, ForeignKey("documents.id"))
    created_on: Mapped[date] = mapped_column(Date)
    last_renewed_on: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date] = mapped_column(Date)
    review_period_months: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text)  # active | lapsed | escalated | retired
    lapsed_on: Mapped[date | None] = mapped_column(Date)
    line_of_business: Mapped[str] = mapped_column(Text, server_default="commercial_fire")
    imported_on: Mapped[date | None] = mapped_column(Date)
    is_seed: Mapped[bool] = mapped_column(Boolean, server_default="true")


# ---------------------------------------------------------------- business transactions
class Quote(Base):
    __tablename__ = "quotes"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(Text, ForeignKey("tenants.id"))
    underwriter_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    quote_date: Mapped[date] = mapped_column(Date)
    sum_insured: Mapped[int] = mapped_column(BigInteger)
    model_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    final_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    competitor_premium: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    outcome: Mapped[str] = mapped_column(Text)  # won | lost | pending
    lost_reason: Mapped[str | None] = mapped_column(Text)
    claims_last_3y: Mapped[int] = mapped_column(Integer, server_default="0")


class QuoteRule(Base):
    __tablename__ = "quote_rules"

    quote_id: Mapped[str] = mapped_column(Text, ForeignKey("quotes.id", ondelete="CASCADE"), primary_key=True)
    rule_id: Mapped[str] = mapped_column(Text, ForeignKey("rules.id"), primary_key=True)
    premium_impact: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")


class Policy(Base):
    __tablename__ = "policies"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(Text, ForeignKey("tenants.id"))
    quote_id: Mapped[str | None] = mapped_column(Text, ForeignKey("quotes.id"))
    sum_insured: Mapped[int] = mapped_column(BigInteger)
    model_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    final_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text)  # active | expired


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    policy_id: Mapped[str | None] = mapped_column(Text, ForeignKey("policies.id"))
    tenant_id: Mapped[str] = mapped_column(Text, ForeignKey("tenants.id"))
    building_id: Mapped[str] = mapped_column(Text, ForeignKey("buildings.id"))
    loss_date: Mapped[date] = mapped_column(Date)
    cause: Mapped[str] = mapped_column(Text)
    amount: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)  # open | settled
    linked_rule_id: Mapped[str | None] = mapped_column(Text, ForeignKey("rules.id"))


# ---------------------------------------------------------------- rule lifecycle
class CostReport(Base):
    __tablename__ = "cost_reports"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    rule_id: Mapped[str] = mapped_column(Text, ForeignKey("rules.id"))
    reported_by: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    report_date: Mapped[date] = mapped_column(Date)
    hours_lost: Mapped[Decimal] = mapped_column(Numeric(6, 1), server_default="0")
    deal_value_lost: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    quote_id: Mapped[str | None] = mapped_column(Text, ForeignKey("quotes.id"))
    note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, server_default="form")  # form | ai_parsed
    is_seed: Mapped[bool] = mapped_column(Boolean, server_default="false")


class RuleReview(Base):
    __tablename__ = "rule_reviews"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    rule_id: Mapped[str] = mapped_column(Text, ForeignKey("rules.id"))
    reviewer_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    submitted_on: Mapped[date] = mapped_column(Date)
    justification: Mapped[str] = mapped_column(Text)
    ai_grade: Mapped[str | None] = mapped_column(Text)  # strong | weak | missing_evidence
    ai_feedback: Mapped[str | None] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(Text)  # pending | renew | lighten | let_lapse
    new_expiry: Mapped[date | None] = mapped_column(Date)
    lighter_proposal: Mapped[str | None] = mapped_column(Text)
    is_seed: Mapped[bool] = mapped_column(Boolean, server_default="false")


class RuleHistory(Base):
    __tablename__ = "rule_history"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    rule_id: Mapped[str] = mapped_column(Text, ForeignKey("rules.id"))
    event: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[str] = mapped_column(Text)  # user id or 'system'
    event_date: Mapped[date] = mapped_column(Date)
    details: Mapped[str | None] = mapped_column(Text)
    is_seed: Mapped[bool] = mapped_column(Boolean, server_default="false")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    rule_id: Mapped[str | None] = mapped_column(Text, ForeignKey("rules.id"))
    kind: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    created_on: Mapped[date] = mapped_column(Date)
    is_read: Mapped[bool] = mapped_column(Boolean, server_default="false")
    is_seed: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Added by app/db/migrations/001_notification_reminders.sql
    dedupe_key: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- settings
class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str | None] = mapped_column(Text)


class ModelPricing(Base):
    __tablename__ = "model_pricing"

    model: Mapped[str] = mapped_column(Text, primary_key=True)
    deployment_env: Mapped[str] = mapped_column(Text)
    input_usd_per_1m: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    cached_input_usd_per_1m: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    output_usd_per_1m: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    kind: Mapped[str] = mapped_column(Text)  # chat | embedding
    notes: Mapped[str | None] = mapped_column(Text)


# ---------------------------------------------------------------- observability
class Trace(Base):
    __tablename__ = "traces"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    user_id: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default="ok")  # ok | error
    error: Mapped[str | None] = mapped_column(Text)


class Span(Base):
    __tablename__ = "spans"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    trace_id: Mapped[str] = mapped_column(Text, ForeignKey("traces.id", ondelete="CASCADE"))
    parent_id: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)  # http | db | llm | embedding | retrieval | graph | tool | internal
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    attributes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, server_default="ok")


class LlmCall(Base):
    __tablename__ = "llm_calls"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    trace_id: Mapped[str | None] = mapped_column(Text, ForeignKey("traces.id", ondelete="SET NULL"))
    span_id: Mapped[str | None] = mapped_column(Text)
    feature: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    input_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    cached_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    reasoning_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    latency_ms: Mapped[int] = mapped_column(Integer)
    ttft_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text)  # ok | error
    error: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RequestLog(Base):
    __tablename__ = "request_logs"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    route: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(Text)
    status_code: Mapped[int] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[str | None] = mapped_column(Text)
    trace_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- chatbot
class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"))
    title: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    session_id: Mapped[str] = mapped_column(Text, ForeignKey("chat_sessions.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(Text)  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[list[Any] | None] = mapped_column(JSONB)
    trace_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
