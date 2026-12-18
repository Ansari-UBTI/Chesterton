"""The only module that talks to Azure OpenAI.

Every call records an `llm_calls` row (feature, model, tokens, cost, latency, TTFT) and an `llm`/`embedding`
span in the current trace. Deployment names come from env; prices from `model_pricing`.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Literal

from openai import APIError, APITimeoutError, AsyncAzureOpenAI, AsyncOpenAI
from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.db.models import LlmCall
from app.errors import ProblemError, ServiceUnavailable
from app.obs.cost import price_for
from app.obs.tracing import current_span_id, record_llm_call, span

log = logging.getLogger("chesterton.ai")

Effort = Literal["none", "low", "medium", "high"]

CHAT_ENV = "AZURE_OPENAI_CHAT_DEPLOYMENT"
EMBEDDING_ENV = "AZURE_OPENAI_EMBEDDING_DEPLOYMENT"
MAX_INPUT_CHARS = 20_000
TIMEOUT_S = 30.0
CHAT_TIMEOUT_S = 60.0
EMBED_BATCH = 16

DEMO_PREAMBLE = (
    "All data is fictional demo data for Shield General Insurance (a made-up insurer), Commercial Fire line, "
    "DLF Porur campus. AI advises, humans decide: never claim a rule's status has changed because of your advice."
)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


class AiFailedError(ProblemError):
    status_code = 502
    title = "The AI didn't answer"
    type_ = "/problems/ai-failed"


def ai_enabled() -> bool:
    return get_settings().ai_configured


def ensure_ai() -> None:
    if not ai_enabled():
        raise ServiceUnavailable(
            "AI is not configured. Set AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY and AZURE_OPENAI_CHAT_DEPLOYMENT "
            "in backend/.env. Everything else in Chesterton works without it.",
            title="AI is off",
        )


def sanitize(text: str, limit: int = MAX_INPUT_CHARS) -> str:
    """Strip emails and cap the size of anything sent to the model."""
    return _EMAIL.sub("[email]", text)[:limit]


@lru_cache
def _client() -> AsyncOpenAI:
    s = get_settings()
    base = s.azure_openai_endpoint.rstrip("/")
    if s.azure_openai_api_mode == "classic":
        return AsyncAzureOpenAI(
            azure_endpoint=base, api_key=s.azure_openai_api_key, api_version=s.azure_openai_api_version, max_retries=1
        )
    return AsyncOpenAI(base_url=f"{base}/openai/v1/", api_key=s.azure_openai_api_key, max_retries=1)


def _usage_numbers(usage: Any) -> tuple[int, int, int, int]:
    if usage is None:
        return 0, 0, 0, 0
    prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    pd = getattr(usage, "prompt_tokens_details", None)
    cd = getattr(usage, "completion_tokens_details", None)
    cached = int(getattr(pd, "cached_tokens", 0) or 0) if pd else 0
    reasoning = int(getattr(cd, "reasoning_tokens", 0) or 0) if cd else 0
    return prompt, cached, completion, reasoning


async def _record(
    *,
    feature: str,
    deployment_env: str,
    model: str,
    usage: Any,
    started: float,
    ttft_ms: int | None,
    user_id: str | None,
    error: str | None,
    attrs: dict[str, Any],
) -> None:
    prompt, cached, completion, reasoning = _usage_numbers(usage)
    price = await price_for(deployment_env)
    from app.obs.cost import cost_usd

    latency = int((time.perf_counter() - started) * 1000)
    cost = cost_usd(price, prompt, cached, completion)
    attrs.update(
        {
            "feature": feature,
            "model": model,
            "input_tokens": prompt,
            "cached_tokens": cached,
            "output_tokens": completion,
            "reasoning_tokens": reasoning,
            "cost_usd": cost,
            "ttft_ms": ttft_ms,
        }
    )
    record_llm_call(
        LlmCall(
            id=uuid.uuid4().hex,
            span_id=current_span_id(),
            feature=feature,
            model=model,
            input_tokens=prompt,
            cached_tokens=cached,
            output_tokens=completion,
            reasoning_tokens=reasoning,
            cost_usd=cost,
            latency_ms=latency,
            ttft_ms=ttft_ms,
            status="error" if error else "ok",
            error=error,
            user_id=user_id,
        )
    )


def _friendly(exc: Exception) -> AiFailedError:
    if isinstance(exc, APITimeoutError):
        return AiFailedError("The AI took too long to answer. Please try again.")
    return AiFailedError("The AI service returned an error. Please try again in a moment.")


# ---------------------------------------------------------------- structured output
async def generate_object[T: BaseModel](
    *,
    feature: str,
    schema: type[T],
    system: str,
    user: str,
    user_id: str | None,
    reasoning_effort: Effort = "low",
    max_tokens: int = 6000,
) -> T:
    """Structured output (JSON schema from the Pydantic model), validated, with one retry on a bad object."""
    ensure_ai()
    s = get_settings()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": f"{DEMO_PREAMBLE}\n\n{system}"},
        {"role": "user", "content": sanitize(user)},
    ]
    last_error: Exception | None = None
    for attempt in range(2):
        async with span(f"llm.{feature}", "llm", {"attempt": attempt + 1}) as attrs:
            started = time.perf_counter()
            try:
                completion = await _client().chat.completions.parse(
                    model=s.azure_openai_chat_deployment,
                    messages=messages,  # type: ignore[arg-type]
                    response_format=schema,
                    max_completion_tokens=max_tokens,
                    reasoning_effort=reasoning_effort,
                    timeout=TIMEOUT_S,
                )
            except (APIError, APITimeoutError) as exc:
                await _record(
                    feature=feature,
                    deployment_env=CHAT_ENV,
                    model=s.azure_openai_chat_deployment,
                    usage=None,
                    started=started,
                    ttft_ms=None,
                    user_id=user_id,
                    error=f"{type(exc).__name__}: {exc}"[:2000],
                    attrs=attrs,
                )
                raise _friendly(exc) from exc
            except ValidationError as exc:
                last_error = exc
                await _record(
                    feature=feature,
                    deployment_env=CHAT_ENV,
                    model=s.azure_openai_chat_deployment,
                    usage=None,
                    started=started,
                    ttft_ms=None,
                    user_id=user_id,
                    error=f"invalid output: {exc}"[:2000],
                    attrs=attrs,
                )
                continue
            message = completion.choices[0].message
            parsed = message.parsed
            error = None if parsed is not None else f"no parsed output (refusal={message.refusal!r})"
            await _record(
                feature=feature,
                deployment_env=CHAT_ENV,
                model=completion.model or s.azure_openai_chat_deployment,
                usage=completion.usage,
                started=started,
                ttft_ms=None,
                user_id=user_id,
                error=error,
                attrs=attrs,
            )
            if parsed is not None:
                return parsed
            last_error = ValueError(error)
    log.warning("%s returned no valid object: %s", feature, last_error)
    raise AiFailedError("The AI's answer didn't match the expected format. Please try again.")


async def generate_text(
    *,
    feature: str,
    system: str,
    user: str,
    user_id: str | None,
    reasoning_effort: Effort = "low",
    max_tokens: int = 2000,
) -> str:
    """Short plain-text answer (explanations, narratives)."""
    ensure_ai()
    s = get_settings()
    async with span(f"llm.{feature}", "llm") as attrs:
        started = time.perf_counter()
        try:
            completion = await _client().chat.completions.create(
                model=s.azure_openai_chat_deployment,
                messages=[
                    {"role": "system", "content": f"{DEMO_PREAMBLE}\n\n{system}"},
                    {"role": "user", "content": sanitize(user)},
                ],
                max_completion_tokens=max_tokens,
                reasoning_effort=reasoning_effort,
                timeout=TIMEOUT_S,
            )
        except (APIError, APITimeoutError) as exc:
            await _record(
                feature=feature,
                deployment_env=CHAT_ENV,
                model=s.azure_openai_chat_deployment,
                usage=None,
                started=started,
                ttft_ms=None,
                user_id=user_id,
                error=f"{type(exc).__name__}: {exc}"[:2000],
                attrs=attrs,
            )
            raise _friendly(exc) from exc
        text = (completion.choices[0].message.content or "").strip()
        await _record(
            feature=feature,
            deployment_env=CHAT_ENV,
            model=completion.model or s.azure_openai_chat_deployment,
            usage=completion.usage,
            started=started,
            ttft_ms=None,
            user_id=user_id,
            error=None if text else "empty answer",
            attrs=attrs,
        )
        if not text:
            raise AiFailedError("The AI returned an empty answer. Please try again.")
        return text


# ---------------------------------------------------------------- streaming chat with tools
@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str

    def args(self) -> dict[str, Any]:
        try:
            value = json.loads(self.arguments or "{}")
            return value if isinstance(value, dict) else {}
        except json.JSONDecodeError:
            return {}


@dataclass
class StreamEvent:
    kind: Literal["text", "tool_calls"]
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


async def stream_chat(
    *,
    feature: str,
    messages: Sequence[dict[str, Any]],
    tools: Sequence[dict[str, Any]] | None,
    user_id: str | None,
    reasoning_effort: Effort = "medium",
    max_tokens: int = 6000,
) -> AsyncIterator[StreamEvent]:
    """One model round: yields text deltas as they arrive, then the tool calls (if any). Records TTFT."""
    ensure_ai()
    s = get_settings()
    async with span(f"llm.{feature}", "llm", {"stream": True}) as attrs:
        started = time.perf_counter()
        ttft: int | None = None
        usage: Any = None
        model = s.azure_openai_chat_deployment
        calls: dict[int, ToolCall] = {}
        error: str | None = None
        try:
            kwargs: dict[str, Any] = {}
            effort = reasoning_effort
            if tools:
                kwargs["tools"] = list(tools)
                # gpt-6-sol on /chat/completions rejects function tools combined with reasoning: tool rounds use 'none'.
                effort = "none"
            attrs["reasoning_effort"] = effort
            completions: Any = _client().chat.completions  # tools are optional: avoid the overload maze
            stream = await completions.create(
                model=s.azure_openai_chat_deployment,
                messages=list(messages),
                max_completion_tokens=max_tokens,
                reasoning_effort=effort,
                stream=True,
                stream_options={"include_usage": True},
                timeout=CHAT_TIMEOUT_S,
                **kwargs,
            )
            async for chunk in stream:
                if chunk.usage is not None:
                    usage = chunk.usage
                if chunk.model:
                    model = chunk.model
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta.content:
                    if ttft is None:
                        ttft = int((time.perf_counter() - started) * 1000)
                    yield StreamEvent("text", text=delta.content)
                for tc in delta.tool_calls or []:
                    if ttft is None:
                        ttft = int((time.perf_counter() - started) * 1000)
                    entry = calls.setdefault(tc.index, ToolCall(id="", name="", arguments=""))
                    if tc.id:
                        entry.id = tc.id
                    if tc.function and tc.function.name:
                        entry.name = tc.function.name
                    if tc.function and tc.function.arguments:
                        entry.arguments += tc.function.arguments
        except (APIError, APITimeoutError) as exc:
            error = f"{type(exc).__name__}: {exc}"[:2000]
            raise _friendly(exc) from exc
        finally:
            await _record(
                feature=feature,
                deployment_env=CHAT_ENV,
                model=model,
                usage=usage,
                started=started,
                ttft_ms=ttft,
                user_id=user_id,
                error=error,
                attrs=attrs,
            )
        if calls:
            yield StreamEvent("tool_calls", tool_calls=[calls[i] for i in sorted(calls)])


# ---------------------------------------------------------------- embeddings
async def embed(texts: Sequence[str], *, feature: str = "embedding", user_id: str | None = None) -> list[list[float]]:
    """Embeddings (text-embedding-ada-002 → 1536 dims), in batches of 16."""
    ensure_ai()
    s = get_settings()
    if not s.azure_openai_embedding_deployment:
        raise ServiceUnavailable("Set AZURE_OPENAI_EMBEDDING_DEPLOYMENT to embed documents.", title="AI is off")
    vectors: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = [sanitize(t, 8000) for t in texts[i : i + EMBED_BATCH]]
        async with span("embedding", "embedding", {"batch": len(batch)}) as attrs:
            started = time.perf_counter()
            try:
                response = await _client().embeddings.create(
                    model=s.azure_openai_embedding_deployment, input=batch, timeout=TIMEOUT_S
                )
            except (APIError, APITimeoutError) as exc:
                await _record(
                    feature=feature,
                    deployment_env=EMBEDDING_ENV,
                    model=s.azure_openai_embedding_deployment,
                    usage=None,
                    started=started,
                    ttft_ms=None,
                    user_id=user_id,
                    error=f"{type(exc).__name__}: {exc}"[:2000],
                    attrs=attrs,
                )
                raise _friendly(exc) from exc
            await _record(
                feature=feature,
                deployment_env=EMBEDDING_ENV,
                model=response.model or s.azure_openai_embedding_deployment,
                usage=response.usage,
                started=started,
                ttft_ms=None,
                user_id=user_id,
                error=None,
                attrs=attrs,
            )
            vectors.extend(d.embedding for d in sorted(response.data, key=lambda d: d.index))
    return vectors
