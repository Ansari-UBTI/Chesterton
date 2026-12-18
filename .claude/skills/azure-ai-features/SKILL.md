---
name: azure-ai-features
description: Azure OpenAI integration for Chesterton (gpt-6-sol chat + text-embedding-ada-002), the seven AI features, RAG on Neon pgvector, knowledge-graph context, the Ask Chesterton chatbot, and observability (traces, tokens, cost, latency). Use for any code that calls a model, embeds text, retrieves documents, or records usage metrics.
---

# Azure AI features

## Client (`src/lib/ai/client.ts`): the only place that talks to Azure
- Use the official `openai` npm SDK against the Azure OpenAI **v1** endpoint (`baseURL = ${AZURE_OPENAI_ENDPOINT}/openai/v1/`, `apiKey = AZURE_OPENAI_API_KEY`). Verify against current Azure docs; if the resource requires the classic API, use `AzureOpenAI` with `AZURE_OPENAI_API_VERSION`.
- `model` = deployment name from env: chat `AZURE_OPENAI_CHAT_DEPLOYMENT` (gpt-6-sol), embeddings `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` (text-embedding-ada-002, 1536 dims).
- gpt-6-sol is a reasoning model: use `max_completion_tokens` (not `max_tokens`), do not send `temperature`/`top_p` unless docs confirm support, pass `reasoning_effort` low for parsing/grading, medium for chat.
- Exported helpers:
  - `generateObject<T>({ feature, schema: ZodSchema<T>, system, user, userId })` → structured output (JSON schema response format), zod-validated, one automatic retry on validation failure.
  - `streamChat({ feature, messages, tools, userId })` → async iterator of text deltas + tool calls; records TTFT.
  - `embed({ texts, feature })` → number[][] (batch ≤ 16).
- Each call: create span (kind `llm`/`embedding`), read `usage` (prompt, cached, completion, reasoning tokens), compute cost from `model_pricing` (NULL price → cost NULL, UI shows "pricing not set"), insert `llm_calls`. Use `after()` from `next/server` so telemetry never slows the response. Timeouts: 30 s (60 s for chat). Friendly error to UI, full error to `llm_calls.error`.

## Observability (`src/lib/obs`)
- `withTrace(name, userId, fn)` creates `traces` row + root span; `span(name, kind, fn, attrs)` nests child spans (db, retrieval, graph, llm, tool). Store `duration_ms`, `status`.
- Middleware/route wrapper writes `request_logs` (route, method, status, duration) for app routes and API routes (sample 100%; it's a demo).
- Cost: `cost_usd = in/1e6 × input_price + cached/1e6 × cached_price + out/1e6 × output_price` (reasoning tokens are billed as output: include if the API reports them separately in completion tokens; don't double count). INR = USD × `app_settings.usd_inr_rate` (if empty, hide INR).
- Admin **Usage & Metrics** queries: totals and per day / feature / model; p50/p95 latency (`percentile_cont`); error rate; avg TTFT; top 10 slowest traces; route latency table. Trace page: span waterfall (horizontal bars offset by start time).

## RAG (Neon pgvector)
- Chunking: ~500 tokens, 60 overlap, keep title + doc id in each chunk header.
- `scripts/embed.ts` (`npm run embed`): find documents without chunks → chunk → embed → insert. Idempotent.
- Retrieval: `ORDER BY embedding <=> $query LIMIT 6` (cosine), plus keyword boost if a rule id (R01) or claim id (CLM-0007) appears in the question (fetch linked docs directly).
- Citations: every chunk carries `[D01]`-style ids; answers must cite them.

## Knowledge-graph context (`src/lib/ai/graph-context.ts`)
Build from tables (no graph DB). Node types: Rule, Person, Role, Document, Claim, GlmFactor, Building, TenantGroup, QuoteStats. Edges: OWNED_BY, FORMERLY_OWNED_BY, DOCUMENTED_IN, TRIGGERED_BY (claim), OVERLAPS (factor), APPLIES_TO (buildings by scope), COSTS (aggregated hours/lost quotes), MITIGATED_BY (D15 drain fix for R01). Same builder feeds the Fence Map UI and a compact text serialization for prompts (`R01 -OWNED_BY-> Vikram Sethi (left 2024-09-30)`).

## The seven features (prompts in `src/lib/ai/prompts/*.ts`, schemas in `src/lib/ai/schemas.ts`)
1. **Rule Finder** (`rule_finder`): input document text → `{ rules: [{ title, description, rule_type, tier, effect_type, effect_value|null, scope (json), original_reason, suggested_owner_role, suggested_review_months, evidence_quote (≤25 words), confidence 0-1 }] }`. Never invent numbers not in the text; null if absent.
2. **Ask Chesterton** (`ask_chesterton`): system prompt = assistant for Shield General pricing rules, made-up data, cite sources, say "I don't know" when not in context, never recommend deleting critical rules, AI advises humans decide. Context = retrieved chunks + graph text for mentioned rules + today's date. Read-only tools: `get_rule(id)`, `get_scorecard(id)`, `search_rules(query)`, `price_tenant(tenantId, withoutRuleIds[])`. Max 4 tool rounds. Stream answer; return citations array.
3. **Justification Checker** (`justification_checker`): input rule, scorecard numbers, double-charge result, source memo, justification → `{ grade: 'strong'|'weak'|'missing_evidence', reasons: string[], what_would_make_it_strong: string, cites: string[] }`. Strong = specific, current, evidence-based, addresses cost and model overlap.
4. **Double-Charge explainer** (`double_charge_explainer`): input deterministic overlap table → 2–3 plain-English sentences. No new numbers.
5. **Lighter-Rule Suggester** (`lighter_rule`): input rule + scorecard + tenants affected → `{ proposal_title, new_effect_value|null, new_scope, rationale, expected_hours_saved_per_quarter, protection_kept }`. Then **recompute** the money impact with the pricing engine; show AI estimate and computed figure side by side.
6. **What-If summary** (`what_if_summary`): input computed what-if (premium deltas, quotes that would have been won, hours) → short narrative.
7. **Cost Report Parser** (`cost_report_parser`): input free text + list of active rules (id, title) + recent quotes of the user → `{ rule_ids[], hours_lost, deal_value_lost|null, quote_id|null, tenant_name|null, confidence }`. User always confirms before saving.

## Guardrails
- AI output never changes rule status by itself. Every decision button is a human action.
- Prompts include: "All data is fictional demo data."
- Strip emails from text sent to the model. Limit input to 20k chars.
- If Azure env vars are missing, features show a disabled state with a clear message (the app still runs; demo check works without AI).
