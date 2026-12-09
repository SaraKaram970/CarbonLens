"""Thin, failure-proof, provider-agnostic LLM wrapper (Anthropic or Groq).

Rules (project brief):
* Provider from .env `LLM_PROVIDER` (anthropic | groq; default in config/settings.yaml `llm.default_provider`).
* Key from .env via python-dotenv; never printed, logged or returned.
* Model and settings per provider in config/settings.yaml `llm.providers`.
* A tiny connection test at startup (model lookup); on any failure the app uses deterministic
  template answers and shows "AI offline – template mode". The app never crashes because of the API.
* The LLM is used ONLY for wording (chat, recommendation wording, report narrative). All numbers
  come from the pipeline and are passed in as compact JSON.

Groq is called through its OpenAI-compatible REST API with the standard library (no extra dependency).
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from carbonlens.config import ROOT, cfg


@dataclass
class LLMStatus:
    online: bool
    model: str
    reason: str          # human-readable, never contains the key
    provider: str = ""

    @property
    def badge(self) -> str:
        return f"AI online – {self.model} ({self.provider})" if self.online else "AI offline – template mode"


class _Backend:
    """Common interface: check() raises on failure; complete() returns text or None."""
    provider = ""

    def __init__(self, key: str, p: dict, s: dict):
        self.key, self.p, self.s = key, p, s

    @property
    def model(self) -> str:
        return self.p["model"]


class _Anthropic(_Backend):
    provider = "anthropic"

    def __init__(self, key, p, s):
        super().__init__(key, p, s)
        import anthropic
        self.client = anthropic.Anthropic(api_key=key, timeout=s["timeout_s"], max_retries=1)

    def check(self) -> None:
        self.client.models.retrieve(self.model)

    def complete(self, system: str, messages: list[dict], max_tokens: int) -> str | None:
        import anthropic
        kw = dict(model=self.model, max_tokens=max_tokens, system=system, messages=messages)
        try:
            r = self.client.messages.create(**kw, output_config={"effort": self.s["effort"]})
        except (TypeError, anthropic.BadRequestError):      # retry once without the effort setting
            r = self.client.messages.create(**kw)
        if r.stop_reason == "refusal":
            return None
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip() or None


class _HTTPError(Exception):
    def __init__(self, code: int, retry_after: float | None = None):
        super().__init__(f"HTTP {code}")
        self.code, self.retry_after = code, retry_after


class _OpenAICompatible(_Backend):
    """Groq (and any OpenAI-compatible endpoint): GET /models/{id}, POST /chat/completions."""
    provider = "groq"

    def _req(self, method: str, path: str, body: dict | None = None) -> dict:
        """One request; on 429 waits once for Retry-After if it is within llm.rate_limit_max_wait_s."""
        try:
            return self._req1(method, path, body)
        except _HTTPError as e:
            wait = e.retry_after if e.retry_after is not None else 2.0
            if e.code != 429 or wait > self.s["rate_limit_max_wait_s"]:
                raise
            time.sleep(wait + 0.5)
            return self._req1(method, path, body)

    def _req1(self, method: str, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(self.p["base_url"].rstrip("/") + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                                              "User-Agent": "carbonlens/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=self.s["timeout_s"]) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                ra = float(e.headers.get("retry-after")) if e.headers and e.headers.get("retry-after") else None
            except ValueError:
                ra = None
            raise _HTTPError(e.code, ra) from None               # never echo the request (it carries the key)

    def check(self) -> None:
        self._req("GET", f"/models/{self.model}")

    def complete(self, system: str, messages: list[dict], max_tokens: int) -> str | None:
        body = {"model": self.model, "max_tokens": max_tokens, "temperature": self.p.get("temperature", 0.2),
                "messages": [{"role": "system", "content": system}] + messages}
        if self.p.get("reasoning_effort"):
            body["reasoning_effort"] = self.p["reasoning_effort"]
        try:
            r = self._req("POST", "/chat/completions", body)
        except _HTTPError as e:                              # retry once without the optional parameter
            if e.code != 400 or "reasoning_effort" not in body:
                raise
            body.pop("reasoning_effort")
            r = self._req("POST", "/chat/completions", body)
        ch = (r.get("choices") or [{}])[0]
        if ch.get("finish_reason") == "content_filter":
            return None
        return ((ch.get("message") or {}).get("content") or "").strip() or None


_BACKENDS = {"anthropic": _Anthropic, "groq": _OpenAICompatible}
_backend: _Backend | None = None
_status: LLMStatus | None = None
last_rejection: str | None = None     # why the last AI answer was discarded (no secrets)


def _settings() -> dict:
    return cfg("settings")["llm"]


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / _settings()["dotenv_file"], override=False)
    except Exception:
        pass


def _provider() -> tuple[str, dict]:
    s = _settings()
    name = os.environ.get(s["provider_env"], "").strip().lower() or s["default_provider"]
    return name, s["providers"].get(name, {})


def status(force: bool = False) -> LLMStatus:
    """Connection test (cached). Never raises."""
    global _backend, _status
    if _status is not None and not force:
        return _status
    s = _settings()
    _load_env()
    name, p = _provider()
    model = p.get("model", "?")
    if name not in _BACKENDS or not p:
        _backend, _status = None, LLMStatus(False, model, f"Unknown LLM_PROVIDER '{name}' (use {' | '.join(_BACKENDS)})", name)
        return _status
    key = os.environ.get(p["api_key_env"], "").strip()
    if not key:
        _backend, _status = None, LLMStatus(False, model, f"No {p['api_key_env']} in .env", name)
        return _status
    try:
        b = _BACKENDS[name](key, p, s)
        b.check()
        _backend, _status = b, LLMStatus(True, model, "Connected", name)
    except Exception as e:  # noqa: BLE001 — any failure means template mode
        _backend, _status = None, LLMStatus(False, model, _describe(e), name)
    return _status


def _describe(e: Exception) -> str:
    code = getattr(e, "code", None) or getattr(e, "status_code", None)
    try:
        import anthropic
        if isinstance(e, anthropic.APIConnectionError):
            return "No connection to the API"
    except Exception:
        pass
    if isinstance(e, (urllib.error.URLError, TimeoutError)):
        return "No connection to the API"
    return {401: "API key rejected (authentication error)", 403: "Access denied for this key",
            404: "Model not available for this key", 429: "Rate limited"}.get(code, f"API error {code}" if code else type(e).__name__)


def complete(system: str, messages: list[dict], max_tokens: int | None = None) -> str | None:
    """Return the model's text, or None on any problem (caller then uses its template)."""
    global _status, last_rejection
    if not status().online or _backend is None:
        return None
    try:
        text = _backend.complete(system, messages, max_tokens or _settings()["max_tokens"])
        if text:
            from carbonlens.agents.grounding import ungrounded
            prompt = "\n".join([system] + [str(m.get("content", "")) for m in messages])
            bad = ungrounded(text, prompt)
            if bad:                                          # a number not from the pipeline -> template answer
                last_rejection = f"AI answer discarded: number(s) not in pipeline data: {', '.join(bad[:5])}"
                return None
        return text
    except Exception as e:  # noqa: BLE001
        reason = _describe(e)
        if reason.startswith(("API key rejected", "Model not available", "Access denied")):
            _status = LLMStatus(False, _status.model, reason, _status.provider)
        return None
