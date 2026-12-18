"""Knowledge graph built from tables (no graph DB). Feeds the Fence Map / Knowledge Graph UI and the
compact text context for Ask Chesterton, e.g. `R01 -OWNED_BY-> Vikram Sethi (left 2024-09-30)`.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Claim, Document, RuleHistory
from app.domain.double_charge import is_double_charge
from app.domain.lifecycle import accountable_owner_id, display_status, is_orphan
from app.domain.pricing import QuoteContext, scope_matches
from app.domain.scorecard import CLAIM_CAUSE_BY_RULE
from app.domain.types import Building, Person, Tenant
from app.format import format_inr
from app.services.rules_view import RuleContext

MITIGATION_WORDS = ("widened", "installed", "fixed", "barrier", "sump pump", "repaired", "no basement flooding")


@dataclass
class Node:
    id: str
    type: str  # rule | person | role | document | claim | glm_factor | building | quote_stats
    label: str
    sub: str = ""
    status: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Edge:
    source: str
    target: str
    label: str
    kind: str = "default"  # default | orphan | double_charge | mitigation | trigger

    @property
    def id(self) -> str:
        return f"{self.source}|{self.label}|{self.target}"


@dataclass
class Graph:
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: dict[str, Edge] = field(default_factory=dict)

    def add(self, node: Node) -> str:
        self.nodes.setdefault(node.id, node)
        return node.id

    def link(self, source: str, target: str, label: str, kind: str = "default") -> None:
        e = Edge(source, target, label, kind)
        self.edges.setdefault(e.id, e)

    def neighbourhood(self, root: str) -> Graph:
        """The root, its direct neighbours, and edges between those (Fence Map)."""
        keep = {root}
        for e in self.edges.values():
            if e.source == root:
                keep.add(e.target)
            elif e.target == root:
                keep.add(e.source)
        for e in list(self.edges.values()):  # second hop for documents of claims and factor docs
            if e.source in keep and self.nodes[e.source].type in {"claim", "glm_factor"}:
                keep.add(e.target)
        g = Graph()
        for nid in keep:
            g.nodes[nid] = self.nodes[nid]
        for e in self.edges.values():
            if e.source in keep and e.target in keep:
                g.edges[e.id] = e
        return g


@dataclass(frozen=True)
class GraphFacts:
    documents: list[tuple[str, str, str, date | None, str]]  # id, title, doc_type, date, body
    claims: list[tuple[str, str | None, str, date, float, str]]  # id, linked rule, cause, date, amount, building
    created_by: dict[str, str]  # rule id → actor of the 'created' event


async def load_graph_facts(session: AsyncSession) -> GraphFacts:
    docs = [(d.id, d.title, d.doc_type, d.doc_date, d.body) for d in (await session.scalars(select(Document))).all()]
    claims = [
        (c.id, c.linked_rule_id, c.cause, c.loss_date, float(c.amount), c.building_id)
        for c in (await session.scalars(select(Claim))).all()
    ]
    created_rows = await session.execute(
        select(RuleHistory.rule_id, RuleHistory.actor_id).where(RuleHistory.event == "created")
    )
    created = dict(created_rows.tuples().all())
    return GraphFacts(docs, claims, created)


def _person_node(p: Person) -> Node:
    sub = f"left {p.left_on.isoformat()}" if p.has_left and p.left_on else p.title
    return Node(f"person:{p.id}", "person", p.name, sub, "left" if p.has_left else "active", {"user_id": p.id})


def build_graph(
    rc: RuleContext, facts: GraphFacts, buildings: dict[str, Building], tenants: dict[str, Tenant]
) -> Graph:
    g = Graph()
    docs = {d[0]: d for d in facts.documents}
    model_doc = next((d for d in facts.documents if d[2] == "model_doc"), None)
    tenants_by_building: dict[str, list[Tenant]] = defaultdict(list)
    for t in tenants.values():
        tenants_by_building[t.building_id].append(t)

    def doc_node(doc_id: str) -> str | None:
        d = docs.get(doc_id)
        if d is None:
            return None
        return g.add(
            Node(
                f"doc:{d[0]}",
                "document",
                d[0],
                d[1],
                data={"doc_id": d[0], "doc_type": d[2], "date": d[3].isoformat() if d[3] else None},
            )
        )

    for rule in rc.rules:
        owner = rc.owner(rule)
        status = display_status(rule, owner, rc.today, last_event=rc.last_events.get(rule.id)).value
        rid = g.add(
            Node(f"rule:{rule.id}", "rule", rule.id, rule.title, status, {"rule_id": rule.id, "tier": rule.tier})
        )

        if owner is not None:
            pid = g.add(_person_node(owner))
            g.link(rid, pid, "OWNED_BY", "orphan" if owner.has_left else "default")
            role = g.add(
                Node(
                    f"role:{rc.rows[rule.id].owner_role}", "role", rc.rows[rule.id].owner_role.replace("_", " ").title()
                )
            )
            g.link(pid, role, "HOLDS" if not owner.has_left else "HELD")
        if is_orphan(owner):
            chief = rc.people.get(accountable_owner_id(rule, owner))
            if chief:
                g.link(rid, g.add(_person_node(chief)), "ACCOUNTABLE_TO", "orphan")
        creator = facts.created_by.get(rule.id)
        if creator and creator != rule.owner_user_id and creator in rc.people:
            g.link(rid, g.add(_person_node(rc.people[creator])), "FORMERLY_OWNED_BY")

        source = rc.rows[rule.id].source_document_id
        if source and (dn := doc_node(source)):
            g.link(rid, dn, "DOCUMENTED_IN")

        for cid, linked, cause, loss_date, amount, building in facts.claims:
            if linked != rule.id:
                continue
            cn = g.add(
                Node(
                    f"claim:{cid}",
                    "claim",
                    cid,
                    f"{cause.replace('_', ' ')} · {format_inr(amount)}",
                    data={"claim_id": cid, "date": loss_date.isoformat(), "building_id": building},
                )
            )
            g.link(rid, cn, "TRIGGERED_BY", "trigger")
            for d in facts.documents:
                if cid in d[1] or cid in d[4]:
                    if d[0] == source:
                        continue
                    dn = doc_node(d[0])
                    if dn:
                        g.link(cn, dn, "DOCUMENTED_IN")
                        if d[2] == "claim_note" and any(w in d[4].lower() for w in MITIGATION_WORDS):
                            g.link(rid, dn, "MITIGATED_BY", "mitigation")

        if rule.overlaps_glm_factor:
            fid = g.add(
                Node(
                    f"factor:{rule.overlaps_glm_factor}",
                    "glm_factor",
                    rule.overlaps_glm_factor.replace("_", " "),
                    "GLM v4.2 factor",
                )
            )
            g.link(rid, fid, "OVERLAPS", "double_charge" if is_double_charge(rule) else "default")
            if model_doc and (dn := doc_node(model_doc[0])):
                g.link(fid, dn, "DOCUMENTED_IN")

        if rule.scope == {"campus": "all"}:
            g.link(rid, g.add(Node("building:campus", "building", "DLF Porur", "All 11 buildings")), "APPLIES_TO")
        elif "model" not in rule.scope and "transaction" not in rule.scope:
            for b in buildings.values():
                if any(
                    scope_matches(
                        rule.scope, t, b, QuoteContext(start_date=rc.today, sum_insured=float(t.declared_sum_insured))
                    )
                    for t in tenants_by_building.get(b.id, [])
                ):
                    g.link(
                        rid,
                        g.add(
                            Node(
                                f"building:{b.id}",
                                "building",
                                b.name,
                                f"{b.flood_zone} flood zone",
                                data={"building_id": b.id},
                            )
                        ),
                        "APPLIES_TO",
                    )

        card = rc.scorecard(rule)
        if card.quotes_affected or card.hours_lost:
            qs = g.add(
                Node(
                    f"stats:{rule.id}",
                    "quote_stats",
                    f"{card.lost_quotes_with_rule} lost quotes",
                    f"{card.hours_lost:g} h lost · {format_inr(card.premium_added)} added (12m)",
                    data={"rule_id": rule.id},
                )
            )
            g.link(rid, qs, "COSTS")
        if CLAIM_CAUSE_BY_RULE.get(rule.id) and card.related_claims_since_created:
            g.nodes[rid].data["related_claims"] = card.related_claims_since_created
    return g


_SAFE = re.compile(r"\s+")


def serialize(g: Graph, roots: list[str] | None = None) -> str:
    """Compact text for prompts: one edge per line."""
    lines = []
    for e in g.edges.values():
        if roots and not any(e.source == f"rule:{r}" or e.target == f"rule:{r}" for r in roots):
            continue
        s, t = g.nodes[e.source], g.nodes[e.target]
        left = s.label if s.type == "rule" else f"{s.label} ({s.sub})" if s.sub else s.label
        right = f"{t.label} ({t.sub})" if t.sub else t.label
        lines.append(_SAFE.sub(" ", f"{left} -{e.label}-> {right}"))
    return "\n".join(sorted(lines))


async def load_graph(session: AsyncSession, rc: RuleContext) -> Graph:
    from app.db.repo import load_buildings, load_tenants

    return build_graph(rc, await load_graph_facts(session), await load_buildings(session), await load_tenants(session))
