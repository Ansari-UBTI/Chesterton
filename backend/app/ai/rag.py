"""RAG over `documents` with Neon pgvector (`document_chunks.embedding vector(1536)`)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import embed
from app.db.models import Claim, Document, DocumentChunk, Rule
from app.obs.tracing import span

CHUNK_CHARS = 2000  # ≈ 500 tokens
OVERLAP_CHARS = 240  # ≈ 60 tokens
TOP_K = 6
RULE_ID = re.compile(r"\bR\d{2}\b", re.IGNORECASE)
CLAIM_ID = re.compile(r"\bCLM-\d{4}\b", re.IGNORECASE)
DOC_ID = re.compile(r"\bD\d{2}\b", re.IGNORECASE)


def chunk_text(doc_id: str, title: str, body: str) -> list[str]:
    """~500-token chunks with ~60-token overlap, cut on paragraph/sentence boundaries; every chunk carries
    `[D01] Title` so the model can cite it."""
    header = f"[{doc_id}] {title}\n"
    text = body.strip()
    if len(text) <= CHUNK_CHARS:
        return [header + text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + CHUNK_CHARS)
        if end < len(text):
            cut = max(text.rfind("\n\n", start, end), text.rfind(". ", start, end))
            if cut > start + CHUNK_CHARS // 2:
                end = cut + 1
        chunks.append(header + text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP_CHARS, start + 1)
    return chunks


async def embed_document(session: AsyncSession, doc: Document, user_id: str | None = None) -> int:
    """Chunk + embed one document (replaces existing chunks). Caller owns the transaction."""
    pieces = chunk_text(doc.id, doc.title, doc.body)
    vectors = await embed(pieces, user_id=user_id)
    existing = (await session.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc.id))).all()
    for row in existing:
        await session.delete(row)
    await session.flush()
    for i, (content, vector) in enumerate(zip(pieces, vectors, strict=True)):
        session.add(
            DocumentChunk(
                document_id=doc.id, chunk_index=i, content=content, token_count=len(content) // 4, embedding=vector
            )
        )
    return len(pieces)


async def documents_without_chunks(session: AsyncSession) -> list[Document]:
    has_chunks = exists().where(DocumentChunk.document_id == Document.id, DocumentChunk.embedding.is_not(None))
    return list((await session.scalars(select(Document).where(~has_chunks).order_by(Document.id))).all())


@dataclass(frozen=True)
class Retrieved:
    document_id: str
    title: str
    content: str
    score: float  # cosine similarity (1 = identical); 1.0 for direct keyword hits


async def _keyword_docs(session: AsyncSession, question: str) -> list[Document]:
    """Documents linked by id: rule ids → their source memo; claim ids / doc ids → those documents."""
    ids: set[str] = {m.upper() for m in DOC_ID.findall(question)}
    rule_ids = [m.upper() for m in RULE_ID.findall(question)]
    claim_ids = [m.upper() for m in CLAIM_ID.findall(question)]
    if rule_ids:
        rows = (await session.execute(select(Rule.source_document_id).where(Rule.id.in_(rule_ids)))).scalars()
        ids.update(r for r in rows if r)
        linked_claims = (await session.execute(select(Claim.id).where(Claim.linked_rule_id.in_(rule_ids)))).scalars()
        claim_ids.extend(linked_claims)
    conditions = [Document.id.in_(ids)] if ids else []
    conditions += [Document.body.ilike(f"%{c}%") for c in claim_ids] + [
        Document.title.ilike(f"%{c}%") for c in claim_ids
    ]
    if not conditions:
        return []
    return list((await session.scalars(select(Document).where(or_(*conditions)).order_by(Document.id))).all())


async def retrieve(
    session: AsyncSession, question: str, *, k: int = TOP_K, user_id: str | None = None
) -> list[Retrieved]:
    """Cosine top-k chunks + direct keyword hits; falls back to keyword search if nothing is embedded yet."""
    async with span("rag.retrieve", "retrieval", {"k": k}) as attrs:
        results: dict[str, Retrieved] = {}
        for doc in await _keyword_docs(session, question):
            results[f"{doc.id}:kw"] = Retrieved(
                doc.id, doc.title, f"[{doc.id}] {doc.title}\n{doc.body[:CHUNK_CHARS]}", 1.0
            )

        embedded = await session.scalar(
            select(func.count()).select_from(DocumentChunk).where(DocumentChunk.embedding.is_not(None))
        )
        if embedded:
            [vector] = await embed([question], feature="embedding", user_id=user_id)
            distance = DocumentChunk.embedding.cosine_distance(vector)
            rows = (
                await session.execute(
                    select(DocumentChunk, Document.title, distance.label("d"))
                    .join(Document, Document.id == DocumentChunk.document_id)
                    .order_by(distance)
                    .limit(k)
                )
            ).all()
            for chunk, title, d in rows:
                results.setdefault(
                    f"{chunk.document_id}:{chunk.chunk_index}",
                    Retrieved(chunk.document_id, title, chunk.content, 1 - float(d)),
                )
        else:
            words = re.findall(r"[a-zA-Z]{4,}", question.lower())[:6]
            if words:
                docs = (
                    await session.scalars(
                        select(Document).where(or_(*[Document.body.ilike(f"%{w}%") for w in words])).limit(k)
                    )
                ).all()
                for doc in docs:
                    results.setdefault(
                        f"{doc.id}:kw",
                        Retrieved(doc.id, doc.title, f"[{doc.id}] {doc.title}\n{doc.body[:CHUNK_CHARS]}", 0.5),
                    )
            attrs["fallback"] = "keyword"
        ranked = sorted(results.values(), key=lambda r: r.score, reverse=True)[: k + 3]
        attrs.update({"hits": len(ranked), "documents": sorted({r.document_id for r in ranked})})
        return ranked


def format_context(chunks: list[Retrieved]) -> str:
    return "\n\n---\n\n".join(c.content for c in chunks)
