from carbonlens.agents.explanation_agent import ExplanationAgent
from carbonlens.agents.recommendations_agent import RecommendationsAgent


def test_highest_month_answer_has_real_numbers(results):
    a = ExplanationAgent(results)
    text, nums, intent = a.template_answer("Why are my emissions highest in this month?")
    assert intent == "month"
    top = results.analysis["hotspots"]["highest_month_total"]
    assert f"{results.monthly.set_index('month').loc[top].onsite_t:,.0f}" in text
    assert "Simulated" in text


def test_cbam_saving_answer(results):
    a = ExplanationAgent(results)
    text, _, intent = a.template_answer("How much CBAM cost do I save with actual data vs defaults?")
    assert intent == "cbam_saving"
    assert f"{results.cbam['HRC']['default']['cost_per_t']:,.2f}" in text
    assert "Benchmark effect" in text and "unverified" in text


def test_ask_never_crashes_without_llm(results, monkeypatch):
    from carbonlens.agents import llm
    monkeypatch.setattr(llm, "complete", lambda *a, **k: None)
    out = ExplanationAgent(results).ask("anything at all?")
    assert out.mode == "template" and out.text


def test_no_compliance_language(results):
    a = ExplanationAgent(results)
    for q in ("readiness?", "How much CBAM cost do I save?", "pcf", "options to reduce"):
        t = a.template_answer(q)[0].lower()
        assert "compliant" not in t.replace("non-compliant", "")


def test_recommendation_cards(results):
    cards = RecommendationsAgent(results).cards().data["cards"]
    assert cards and all("text" in c for c in cards)
    assert any("TO_VERIFY" in c["text"] for c in cards)


def test_llm_context_hides_implied_production(results):
    from carbonlens.agents.context import compact_context
    ctx = compact_context(results)
    assert "production_t" not in ctx["kpis"] and "never state an annual production" in ctx["data_note"]
