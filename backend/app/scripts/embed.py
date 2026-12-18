"""Embed every document that has no chunks yet into `document_chunks` (text-embedding-ada-002, 1536 dims).

    uv run python -m app.scripts.embed          # from backend/
    npm run embed                               # from frontend/ (same thing)

Idempotent: documents that already have embedded chunks are skipped. Use --all to re-embed everything.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import select

from app.ai.client import ai_enabled
from app.ai.rag import documents_without_chunks, embed_document
from app.db.models import Document
from app.db.session import get_engine, get_sessionmaker
from app.obs.tracing import flush_pending, start_trace


async def main(everything: bool) -> int:
    if not ai_enabled():
        print("Azure OpenAI is not configured (AZURE_OPENAI_* in backend/.env). Nothing embedded.", file=sys.stderr)
        return 2
    try:
        async with get_sessionmaker()() as session:
            docs = (
                list((await session.scalars(select(Document).order_by(Document.id))).all())
                if everything
                else await documents_without_chunks(session)
            )
            if not docs:
                print("All documents are already embedded.")
                return 0
            total = 0
            async with start_trace("script.embed", None):
                for doc in docs:
                    n = await embed_document(session, doc)
                    await session.commit()
                    total += n
                    print(f"  {doc.id}  {n} chunk(s)  {doc.title}")
            print(f"Embedded {len(docs)} document(s), {total} chunk(s).")
        await flush_pending()
    finally:
        await get_engine().dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--all", action="store_true", help="re-embed every document")
    raise SystemExit(asyncio.run(main(parser.parse_args().all)))
