"""Ask Chesterton: RAG + knowledge-graph context + read-only tools, streamed as Server-Sent Events."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import prompts
from app.ai.client import DEMO_PREAMBLE, sanitize, stream_chat
from app.ai.features import graph_context
from app.ai.rag import RULE_ID, format_context, retrieve
from app.db.models import ChatMessage, ChatSession, Claim, Document, Rule
from app.db.session import get_sessionmaker
from app.domain.lifecycle import display_status
from app.errors import ProblemError
from app.format import format_inr
from app.obs.tracing import current_trace, span, start_trace
from app.services.pricing import load_book
from app.services.rules_view import RuleContext, load_rule_context, summary

MAX_TOOL_ROUNDS = 4
HISTORY_MESSAGES = 8
CITATION = re.compile(r"\[(D\d{2}|R\d{2}|CLM-\d{4})\]")

SUGGESTED_QUESTIONS = [
    "Why did R01 exist and what changed?",
    "Which rules double charge the GLM?",
    "What would Talon Data Centre pay without R02?",
    "Which rules expire in the next two weeks, and who owns them?",
    "Why is R06 escalated instead of lapsing?",
]

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_rule",
            "description": "Live status, owner, expiry, effect and reason of one rule.",
            "parameters": {
                "type": "object",
                "properties": {"rule_id": {"type": "string", "description": "e.g. R01"}},
                "required": ["rule_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_scorecard",
            "description": (
                "Cost (hours, lost quotes, premium added, last 12 months) vs benefit (related claims) of a rule."
            ),
            "parameters": {
                "type": "object",
                "properties": {"rule_id": {"type": "string"}},
                "required": ["rule_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_rules",
            "description": "Find rules whose id, title, reason or owner matches the query.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "price_tenant",
            "description": "Price a tenant with the pricing engine, optionally without some rules (what-if).",
            "parameters": {
                "type": "object",
                "properties": {
                    "tenant": {"type": "string", "description": "Tenant id (T021) or company name"},
                    "without_rule_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["tenant", "without_rule_ids"],
                "additionalProperties": False,
            },
        },
    },
]


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _tool(session: AsyncSession, rc: RuleContext, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name in {"get_rule", "get_scorecard"}:
        rule = rc.rule(str(args.get("rule_id", "")).upper())
        if rule is None:
            return {"error": f"No rule {args.get('rule_id')}"}
        if name == "get_rule":
            s = summary(rc, rule)
            return {
                k: s[k]
                for k in (
                    "id",
                    "title",
                    "tier",
                    "effect_label",
                    "display_status",
                    "days_left",
                    "owner",
                    "accountable",
                    "is_orphan",
                    "double_charge",
                )
            } | {"expiry_date": rule.expiry_date.isoformat(), "original_reason": rc.rows[rule.id].original_reason}
        c = rc.scorecard(rule)
        return {
            "rule_id": rule.id,
            "hours_lost_12m": c.hours_lost,
            "deal_value_lost_12m": format_inr(c.deal_value_lost),
            "premium_added_12m": format_inr(c.premium_added),
            "lost_quotes_with_rule": c.lost_quotes_with_rule,
            "quotes_affected": c.quotes_affected,
            "related_claims_since_created": c.related_claims_since_created,
            "model_already_prices": c.model_already_prices,
            "verdict": c.verdict,
        }
    if name == "search_rules":
        words = [w for w in str(args.get("query", "")).lower().split() if len(w) > 2]
        hits = []
        for r in rc.rules:
            owner = rc.owner(r)
            hay = f"{r.id} {r.title} {rc.rows[r.id].original_reason} {owner.name if owner else ''}".lower()
            if not words or any(w in hay for w in words):
                hits.append(
                    {
                        "id": r.id,
                        "title": r.title,
                        "status": display_status(r, rc.owner(r), rc.today).value,
                        "expiry": r.expiry_date.isoformat(),
                    }
                )
        return {"rules": hits[:8]}
    if name == "price_tenant":
        book = await load_book(session)
        key = str(args.get("tenant", "")).strip().lower()
        tenant = book.tenants.get(key.upper()) or next(
            (t for t in book.tenants.values() if key and key in t.company_name.lower()), None
        )
        if tenant is None:
            return {"error": f"No tenant matching {args.get('tenant')}"}
        without = tuple(str(x).upper() for x in args.get("without_rule_ids") or [])
        full = book.price(tenant)
        what_if = book.price(tenant, without=without) if without else full
        return {
            "tenant": f"{tenant.id} {tenant.company_name}",
            "sum_insured": format_inr(tenant.declared_sum_insured),
            "model_premium": format_inr(full.model.premium, compact=False),
            "final_premium": format_inr(full.final_premium, compact=False),
            "rule_steps": [f"{s.rule_id}: {format_inr(s.impact, compact=False)}" for s in full.steps],
            "without": list(without),
            "final_premium_without": format_inr(what_if.final_premium, compact=False),
            "flags": [f.message for f in full.flags],
        }
    return {"error": f"Unknown tool {name}"}


async def _citations(session: AsyncSession, text: str) -> list[dict[str, str]]:
    ids = list(dict.fromkeys(CITATION.findall(text)))
    out: list[dict[str, str]] = []
    for cid in ids:
        if cid.startswith("D"):
            d = await session.get(Document, cid)
            if d:
                out.append({"id": cid, "kind": "document", "label": d.title})
        elif cid.startswith("R"):
            r = await session.get(Rule, cid)
            if r:
                out.append({"id": cid, "kind": "rule", "label": r.title})
        else:
            c = await session.get(Claim, cid)
            if c:
                out.append(
                    {"id": cid, "kind": "claim", "label": f"{c.cause.replace('_', ' ')} · {format_inr(c.amount)}"}
                )
    return out


async def _rules_table(rc: RuleContext) -> str:
    rows = []
    for r in rc.rules:
        s = summary(rc, r)
        rows.append(
            f"[{r.id}] {r.title} | {s['effect_label']} | tier {r.tier} | {s['display_status']} | "
            f"expires {r.expiry_date} | "
            f"owner {s['owner']['name']}{' (left)' if s['is_orphan'] else ''}"
        )
    return "\n".join(rows)


async def ask(user_id: str, question: str, session_id: str | None) -> AsyncIterator[str]:
    """SSE stream: `session`, then `delta` events, then `done` (citations) or `error`."""
    question = sanitize(question.strip(), 4000)
    async with get_sessionmaker()() as session:
        if session_id:
            chat = await session.get(ChatSession, session_id)
            if chat is None or chat.user_id != user_id:
                chat = None
        else:
            chat = None
        if chat is None:
            chat = ChatSession(id=uuid.uuid4().hex, user_id=user_id, title=question[:80])
            session.add(chat)
        history = (
            await session.scalars(
                select(ChatMessage)
                .where(ChatMessage.session_id == chat.id)
                .order_by(ChatMessage.created_at.desc())
                .limit(HISTORY_MESSAGES)
            )
        ).all()
        session.add(ChatMessage(id=uuid.uuid4().hex, session_id=chat.id, role="user", content=question))
        await session.commit()
        yield _sse("session", {"session_id": chat.id, "title": chat.title})

        answer = ""
        try:
            async with start_trace("ai.ask_chesterton", user_id):
                trace = current_trace()
                rc = await load_rule_context(session)
                docs = await retrieve(session, question, user_id=user_id)
                mentioned = sorted({m.upper() for m in RULE_ID.findall(question)})
                graph = await graph_context(session, rc, mentioned)
                context = (
                    f"TODAY (simulated): {rc.today.isoformat()}\n\nRULES:\n{await _rules_table(rc)}\n\n"
                    f"KNOWLEDGE GRAPH{' for ' + ', '.join(mentioned) if mentioned else ''}:\n{graph[:6000]}\n\n"
                    f"RETRIEVED DOCUMENTS:\n{format_context(docs)}"
                )
                messages: list[dict[str, Any]] = [
                    {"role": "system", "content": f"{DEMO_PREAMBLE}\n\n{prompts.ASK_CHESTERTON}"},
                    {"role": "system", "content": f"CONTEXT:\n{context}"},
                ]
                messages += [{"role": m.role, "content": m.content} for m in reversed(history)]
                messages.append({"role": "user", "content": question})

                for round_ in range(MAX_TOOL_ROUNDS + 1):
                    tools = TOOLS if round_ < MAX_TOOL_ROUNDS else None
                    tool_calls = []
                    async for ev in stream_chat(
                        feature="ask_chesterton", messages=messages, tools=tools, user_id=user_id
                    ):
                        if ev.kind == "text":
                            answer += ev.text
                            yield _sse("delta", {"text": ev.text})
                        else:
                            tool_calls = ev.tool_calls
                    if not tool_calls:
                        break
                    messages.append(
                        {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": c.id,
                                    "type": "function",
                                    "function": {"name": c.name, "arguments": c.arguments or "{}"},
                                }
                                for c in tool_calls
                            ],
                        }
                    )
                    for call in tool_calls:
                        yield _sse("tool", {"name": call.name})
                        async with span(f"tool.{call.name}", "tool", {"args": call.args()}):
                            result = await _tool(session, rc, call.name, call.args())
                        messages.append(
                            {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, ensure_ascii=False)}
                        )

                citations = await _citations(session, answer)
                message_id = uuid.uuid4().hex
                session.add(
                    ChatMessage(
                        id=message_id,
                        session_id=chat.id,
                        role="assistant",
                        content=answer or "I don't know from Chesterton's records.",
                        citations=citations,
                        trace_id=trace.id if trace else None,
                    )
                )
                await session.commit()
            yield _sse(
                "done", {"message_id": message_id, "citations": citations, "trace_id": trace.id if trace else None}
            )
        except ProblemError as exc:
            yield _sse("error", {"title": exc.title, "detail": exc.detail})
        except Exception:
            yield _sse(
                "error",
                {"title": "Something went wrong", "detail": "Ask Chesterton could not answer. Please try again."},
            )
