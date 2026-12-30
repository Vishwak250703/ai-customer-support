"""
LLM access: streaming, fallback between models, and a daily cap.

Plain HTTP instead of the vendor SDKs: two small protocols, about 25 MB less memory on a 512 MB
host, and no hidden SDK retries. (In sme-docassist, silent retries made a 1 s answer look like 7 s.)

Groq's free tier allows about 100 requests a day PER MODEL, so three models in a chain give three
times the quota. A rate-limited model is skipped until its limit resets.

On Groq, the reply format is enforced by a JSON schema (strict mode), so a model can't skip the
decision. That rules out streaming there, which costs nothing noticeable: complete answers take
about 0.3 to 0.6 s. Other providers stream text that starts with a decision line.
"""
import json
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional

import httpx

from app.config import Settings, settings
from app.utils.logger import get_logger

log = get_logger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1"
ANTHROPIC_URL = "https://api.anthropic.com/v1"
GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
ANTHROPIC_MODELS = ["claude-haiku-5-5"]
STRICT_JSON_MODELS = {"openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"}   # Groq docs: structured outputs

DECISIONS = ["ANSWER", "SMALLTALK", "NO_ANSWER", "ESCALATE", "OUT_OF_SCOPE"]
# The order matters: the model decides and names its sources before it writes the reply
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": DECISIONS},
        "sources": {"type": "array", "items": {"type": "string"}},
        "reply": {"type": "string"},
    },
    "required": ["decision", "sources", "reply"],
    "additionalProperties": False,
}

_SOURCE_ID = re.compile(r"\W*(A\d+|ORDER)\b")


class LLMUnavailable(Exception):
    """No model could answer. The engine then answers from the FAQ without an LLM."""


class ModelError(Exception):
    def __init__(self, message: str, status: int = 0, retry_after: float = 0.0):
        super().__init__(message)
        self.status, self.retry_after = status, retry_after


@dataclass
class Completion:
    """Streamed result. Iterate over it for the text; `model` is set before the first token."""
    model: str
    chunks: Iterator[str] = field(repr=False)

    def __iter__(self) -> Iterator[str]:
        return self.chunks


class LLMClient:
    def __init__(self, cfg: Settings = settings, transport: Optional[httpx.BaseTransport] = None):
        self.cfg = cfg
        self.provider = self._pick_provider()
        self.models = self._pick_models()
        self._http = httpx.Client(timeout=httpx.Timeout(cfg.LLM_TIMEOUT_S, connect=5.0), transport=transport)
        self._cooldown: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._day, self._used = "", 0

    # ── Configuration ─────────────────────────────────────────────────────────

    def _pick_provider(self) -> str:
        choice = self.cfg.LLM_PROVIDER.lower()
        if choice != "auto":
            return choice
        if self.cfg.GROQ_API_KEY:
            return "groq"
        if self.cfg.LLM_BASE_URL and self.cfg.LLM_API_KEY:
            return "openai_compatible"
        if self.cfg.ANTHROPIC_API_KEY and not self.cfg.ANTHROPIC_API_KEY.startswith("sk-ant-your"):
            return "anthropic"
        return "none"

    def _pick_models(self) -> List[str]:
        defaults = {"groq": GROQ_MODELS, "anthropic": ANTHROPIC_MODELS}.get(self.provider, [])
        first = self.cfg.LLM_MODEL or (defaults[0] if defaults else "")
        rest = self.cfg.LLM_FALLBACK_MODELS if self.cfg.LLM_FALLBACK_MODELS is not None else defaults
        return [m for m in dict.fromkeys([first, *rest]) if m]

    @property
    def enabled(self) -> bool:
        return self.provider != "none" and bool(self.models)

    @property
    def structured(self) -> bool:
        """True if every model in the chain supports strict JSON. The prompt depends on it."""
        return self.provider == "groq" and set(self.models) <= STRICT_JSON_MODELS

    @property
    def used_today(self) -> int:
        with self._lock:
            return self._used if self._day == _today() else 0

    # ── Public ────────────────────────────────────────────────────────────────

    def available_models(self) -> List[str]:
        now = time.monotonic()
        return [m for m in self.models if self._cooldown.get(m, 0) <= now]

    def stream(self, system: str, messages: List[dict], skip: tuple = ()) -> Completion:
        """Starts the first model that responds. Raises LLMUnavailable if none does."""
        if not self.enabled:
            raise LLMUnavailable("no LLM configured")
        errors = []
        for model in self.available_models():
            if model in skip:
                continue
            if not self._take_from_daily_budget():
                raise LLMUnavailable("daily limit reached")
            try:
                chunks = self._request(model, system, messages)
                first = next(chunks, None)       # errors surface here, before anything is shown
                if first is None:
                    raise ModelError("empty answer")
                return Completion(model, _chain(first, chunks))
            except (ModelError, httpx.HTTPError) as e:
                wait = e.retry_after if isinstance(e, ModelError) else 0
                status = getattr(e, "status", 0)
                if status == 429:
                    self._cooldown[model] = time.monotonic() + (wait or 60)
                elif status in (401, 403):
                    self._cooldown[model] = time.monotonic() + 300
                log.warning("LLM %s failed: %s", model, e)
                errors.append(f"{model}: {e}")
        raise LLMUnavailable("; ".join(errors) or "all models are cooling down")

    def _take_from_daily_budget(self) -> bool:
        with self._lock:
            if self._day != _today():
                self._day, self._used = _today(), 0
            if self._used >= self.cfg.LLM_DAILY_LIMIT:
                return False
            self._used += 1
            return True

    # ── Protocols ─────────────────────────────────────────────────────────────

    def _request(self, model: str, system: str, messages: List[dict]) -> Iterator[str]:
        if self.provider == "anthropic":
            url, headers = f"{ANTHROPIC_URL}/messages", {
                "x-api-key": self.cfg.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01"}
            # Claude may think before answering, and thinking counts towards max_tokens
            body = {"model": model, "system": system, "messages": messages,
                    "max_tokens": max(self.cfg.LLM_MAX_TOKENS, 2000), "stream": True}
            return _strip_thinking(self._sse(url, headers, body, _anthropic_text))

        groq = self.provider == "groq"
        base = GROQ_URL if groq else self.cfg.LLM_BASE_URL.rstrip("/")
        key = self.cfg.GROQ_API_KEY if groq else self.cfg.LLM_API_KEY
        body = {"model": model, "messages": [{"role": "system", "content": system}, *messages],
                "max_tokens": self.cfg.LLM_MAX_TOKENS, "temperature": 0, "stream": True}
        if groq:
            body.update(_groq_reasoning(model))
            body["max_tokens"] = max(self.cfg.LLM_MAX_TOKENS, 1000)      # hidden reasoning counts too
        if self.structured:
            return self._strict_json(f"{base}/chat/completions", key, body)
        return _strip_thinking(self._sse(f"{base}/chat/completions", {"Authorization": f"Bearer {key}"},
                                         body, _openai_text))

    def _strict_json(self, url: str, key: str, body: dict) -> Iterator[str]:
        """Returns the same text as the other providers: decision line, then reply."""
        body = {**body, "stream": False, "response_format": {
            "type": "json_schema", "json_schema": {"name": "support_reply", "strict": True, "schema": REPLY_SCHEMA}}}
        resp = self._http.post(url, headers={"Authorization": f"Bearer {key}"}, json=body)
        if resp.status_code != 200:
            raise ModelError(f"HTTP {resp.status_code} {resp.text[:300]}", resp.status_code,
                             _seconds(resp.headers.get("retry-after")))
        choice = (resp.json().get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        try:
            data = json.loads(content)
            decision, sources, reply = data["decision"], data["sources"], data["reply"]
        except (ValueError, KeyError, TypeError):
            raise ModelError(f"invalid JSON (finish_reason {choice.get('finish_reason')}): {content[:80]!r}") from None
        # The schema allows any text as a source. Only ids may pass, or the customer would see the rest.
        ids = [m.group(1) for m in (_SOURCE_ID.match(str(s)) for s in sources) if m] if decision == "ANSWER" else []
        yield f"{decision}: {', '.join(ids)}\n{reply}"

    def _sse(self, url: str, headers: dict, body: dict, parse) -> Iterator[str]:
        with self._http.stream("POST", url, headers=headers, json=body) as resp:
            if resp.status_code != 200:
                detail = resp.read().decode("utf-8", "replace")[:300]
                raise ModelError(f"HTTP {resp.status_code} {detail}", resp.status_code,
                                 _seconds(resp.headers.get("retry-after")))
            for line in resp.iter_lines():
                if line.startswith("data:") and line[5:].strip() not in ("", "[DONE]"):
                    text = parse(json.loads(line[5:]))
                    if text:
                        yield text


def _groq_reasoning(model: str) -> dict:
    """Hides the reasoning text. Only gpt-oss accepts an effort level here."""
    if "gpt-oss" in model:
        return {"reasoning_format": "hidden", "reasoning_effort": "low"}
    return {"reasoning_format": "hidden"} if "qwen3" in model else {}


def _openai_text(event: dict) -> str:
    if event.get("error"):
        raise ModelError(str(event["error"])[:300])
    choices = event.get("choices") or [{}]
    return (choices[0].get("delta") or {}).get("content") or ""


def _anthropic_text(event: dict) -> str:
    if event.get("type") == "error":
        raise ModelError(str(event.get("error"))[:300])
    delta = event.get("delta") or {}
    return delta.get("text", "") if delta.get("type") == "text_delta" else ""


def _strip_thinking(chunks: Iterator[str]) -> Iterator[str]:
    """Drops a leading <think>…</think> block, in case a model ignores reasoning_format."""
    head, passed = "", False
    for chunk in chunks:
        if passed:
            yield chunk
            continue
        head += chunk
        lead = head.lstrip()
        if lead.startswith("<think>"):
            if "</think>" not in lead:
                continue
            head = lead = re.sub(r"(?s)^<think>.*?</think>\s*", "", lead)
            if not lead:
                continue
        elif "<think>".startswith(lead):
            continue
        passed = True
        if lead:
            yield lead
    if not passed and head.strip() and not head.lstrip().startswith("<think>"):
        yield head


def _chain(first: str, rest: Iterator[str]) -> Iterator[str]:
    yield first
    yield from rest


def _seconds(value: Optional[str]) -> float:
    try:
        return float(value or 0)
    except ValueError:
        return 0.0


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")
