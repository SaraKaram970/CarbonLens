"""Provider-agnostic LLM wrapper: provider switch, key handling and template fallback (no network)."""
import importlib

import pytest


@pytest.fixture
def fresh(monkeypatch):
    from carbonlens.agents import llm
    llm = importlib.reload(llm)                    # undo the conftest offline patch for these unit tests
    monkeypatch.setattr(llm, "_load_env", lambda: None)
    for k in ("LLM_PROVIDER", "GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    yield llm
    importlib.reload(llm)


def test_unknown_provider_goes_offline(fresh, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    st = fresh.status(force=True)
    assert not st.online and "Unknown LLM_PROVIDER" in st.reason and st.badge == "AI offline – template mode"


@pytest.mark.parametrize("prov,env", [("groq", "GROQ_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY")])
def test_missing_key_offline(fresh, monkeypatch, prov, env):
    monkeypatch.setenv("LLM_PROVIDER", prov)
    st = fresh.status(force=True)
    assert not st.online and env in st.reason and fresh.complete("s", [{"role": "user", "content": "x"}]) is None


def test_groq_rejected_key_never_leaks(fresh, monkeypatch):
    secret = "gsk_TESTSECRET_should_never_appear"
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", secret)

    def boom(self, *a, **k):
        raise fresh._HTTPError(401)
    monkeypatch.setattr(fresh._OpenAICompatible, "_req1", boom)
    st = fresh.status(force=True)
    assert not st.online and st.reason == "API key rejected (authentication error)"
    assert secret not in repr(st) and secret not in st.badge


def test_groq_success_and_failure_fallback(fresh, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    calls = []

    def fake(self, method, path, body=None):
        calls.append(path)
        if path.startswith("/models/"):
            return {"id": self.model}
        if len(calls) > 2:
            raise fresh._HTTPError(500)
        return {"choices": [{"finish_reason": "stop", "message": {"content": "Worded text."}}]}
    monkeypatch.setattr(fresh._OpenAICompatible, "_req1", fake)
    st = fresh.status(force=True)
    assert st.online and st.provider == "groq" and "groq" in st.badge
    assert fresh.complete("sys", [{"role": "user", "content": "hi"}]) == "Worded text."
    assert fresh.complete("sys", [{"role": "user", "content": "hi"}]) is None      # API error -> caller uses template


def test_grounding_rejects_invented_numbers():
    from carbonlens.agents.grounding import ungrounded
    prompt = '{"saving_per_shipment_eur": 1317640, "shipment_t": 10000, "cost": 103.22, "floor": 17.54, "markup": 0.1}'
    assert ungrounded("Saves €1,317,640 per 10,000 t shipment (≈ €1.32 M); €103.22/t → ~€17.5/t; mark-up 10 %.", prompt) == []
    assert ungrounded("Annual CBAM ≈ €56.7 million on 549 558 t.", prompt) == ["56.7million", "549558"]


def test_complete_discards_ungrounded_answer(fresh, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    answer = {"text": "Cost is €103.22/t."}

    def fake(self, method, path, body=None):
        if path.startswith("/models/"):
            return {}
        return {"choices": [{"finish_reason": "stop", "message": {"content": answer["text"]}}]}
    monkeypatch.setattr(fresh._OpenAICompatible, "_req1", fake)
    assert fresh.status(force=True).online
    msgs = [{"role": "user", "content": '{"cost_per_t": 103.22}'}]
    assert fresh.complete("sys", msgs) == "Cost is €103.22/t."
    answer["text"] = "Annual CBAM cost is €56.7 million."
    assert fresh.complete("sys", msgs) is None and "56.7" in fresh.last_rejection
