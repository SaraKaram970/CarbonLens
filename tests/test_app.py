"""Every page loads with the reference plant pre-loaded (Streamlit AppTest), and reports export."""
from pathlib import Path
from html.parser import HTMLParser
import re
from string import Formatter

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app"
PAGES = ["Home.py"] + sorted(p.relative_to(APP).as_posix() for p in (APP / "pages").glob("*.py"))


def _run_home(entered=True, lang="en"):
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=120)
    at.session_state["lang"] = lang
    if entered:
        at.session_state["entered"] = True
    return at.run()


def _run_page(page, lang="en", coordinator=None):
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=120)
    at.session_state["entered"] = True
    at.session_state["lang"] = lang
    if coordinator is not None:
        at.session_state["coordinator"] = coordinator
    at.run()
    return at if page == "Home.py" else at.switch_page(page).run()


@pytest.mark.parametrize("page", PAGES)
def test_page_loads(page):
    at = _run_page(page)
    assert not at.exception, [e.message for e in at.exception]


def test_chat_answers_with_numbers():
    from app.components.chat import ask_question
    from app.components.layout import coordinator

    answer = ask_question(coordinator(), "How much CBAM cost do I save with actual data vs defaults?")
    assert "€" in answer.text and "/t" in answer.text


def test_english_chat_default_and_explicit_language_match(monkeypatch):
    from app.components.layout import coordinator

    monkeypatch.setattr("carbonlens.agents.explanation_agent.llm.complete", lambda system, messages: None)
    c = coordinator()
    question = "How much CBAM cost do I save with actual data vs defaults?"
    assert c.ask(question).text == c.ask(question, lang="en").text


def test_arabic_chat_templates_keep_english_number_strings(monkeypatch):
    from app.components.layout import coordinator

    monkeypatch.setattr("carbonlens.agents.explanation_agent.llm.complete", lambda system, messages: None)
    c = coordinator()
    prompts = (
        ("month", "Which month has the highest emissions?", "لماذا كانت انبعاثات شهر يوليو الأعلى؟"),
        ("cbam_saving", "How much CBAM cost do I save with actual data vs defaults?", "ما تكلفة CBAM والتوفير بالقيم الفعلية مقابل الافتراضية؟"),
        ("pcf", "What is my PCF for HRC?", "ما بصمة PCF لمنتج HRC؟"),
        ("readiness", "What is our CBAM readiness?", "ما جاهزية بيانات CBAM؟"),
        ("anomaly", "Which anomalies should I check?", "ما حالات الشذوذ التي ينبغي التحقق منها؟"),
        ("benchmark", "How do we compare with worldsteel?", "كيف نقارن بمعيار worldsteel؟"),
        ("options", "What should we do first to reduce emissions?", "ما التوصية لخفض الانبعاثات؟"),
        ("overview", "Give me an overview.", "أعطني ملخص النتائج."),
    )
    for expected_intent, english, arabic in prompts:
        _, numbers, intent = c.explainer.template_answer(english)
        assert intent == expected_intent
        answer = c.ask(arabic, lang="ar")
        assert answer.data["intent"] == expected_intent
        assert answer.numbers_used == numbers
        assert all(number in answer.text for number in numbers)


@pytest.mark.parametrize("kind", ["monthly", "pcf", "scopes", "cbam", "roadmap", "audit"])
def test_reports_export(results, kind):
    from carbonlens.reporting import export, reports
    rep = reports.build(results, kind)
    assert rep["tables"] and "not a verifier" in rep["narrative"]
    assert export.to_pdf(rep)[:4] == b"%PDF"
    assert len(export.to_csv_zip(rep)) > 100


def _all_markdown(at) -> str:
    return " ".join(m.value for m in at.markdown)


def _rendered_text(at) -> str:
    visible_markdown = re.sub(r"<style\b[^>]*>.*?</style>", "", _all_markdown(at), flags=re.IGNORECASE | re.DOTALL)
    parts = [visible_markdown]
    for name in (
        "caption", "title", "header", "subheader", "text", "info", "warning", "error", "success",
        "button", "page_link", "download_button", "metric", "dataframe", "data_editor",
    ):
        for element in getattr(at, name, ()):
            value = getattr(element, "label", None)
            if value is None:
                value = getattr(element, "value", None)
            if value is not None:
                parts.append(str(value))
    return " ".join(parts)


def test_home_shows_pellet_lever_not_annual_cbam():
    at = _run_home()
    txt = _all_markdown(at)
    assert "Biggest remaining CBAM lever" in txt and "G5.2" in txt
    assert "/yr lower CBAM" not in txt and "per 10,000 t shipment" in txt


def test_home_landing_uses_pipeline_preview_values(results):
    for language in ("en", "ar"):
        at = _run_home(entered=False, lang=language)
        assert not at.exception, [e.message for e in at.exception]
        landing = _rendered_text(at)
        assert "Know your carbon." in landing if language == "en" else "اعرف بصمتك الكربونية" in landing
        assert "Business Rewired Hackathon" not in landing
        assert "هاكاثون Business Rewired" not in landing
        assert "Sustainability & Resource Efficiency" not in landing
    landing = _all_markdown(_run_home(entered=False))
    source = (APP / "components" / "landing.py").read_text(encoding="utf-8")
    assert 'results.pcf["HRC"]["value"]' in source
    assert 'results.cbam["HRC"]["actual"]["cost_per_t"]' in source
    assert 'results.cbam["HRC"]["default"]["cost_per_t"]' in source
    assert 'results.analysis["readiness"]["score_pct"]' in source
    assert f'{results.pcf["HRC"]["value"]:,.0f}' in landing
    assert f'€{results.cbam["HRC"]["actual"]["cost_per_t"]:,.0f}' in landing
    assert f'€{results.cbam["HRC"]["default"]["cost_per_t"]:,.0f}' in landing
    readiness = f'{results.analysis["readiness"]["score_pct"]:.0f}'
    assert f'>{readiness}<span class="cl-preview-unit">%</span>' in landing
    illustrations = (APP / "components" / "illustrations.py").read_text(encoding="utf-8")
    assert not re.search(r"<text\b", illustrations, re.IGNORECASE)
    forbidden_copy = (
        "From plant data to better decisions",
        "Scope 1·2·3",
        "Product Carbon Footprint",
        "CBAM actual vs default",
        "Audit trail for every number",
        "CBAM intelligence for Egyptian steel exporters",
    )
    assert not any(copy in landing for copy in forbidden_copy)


def test_landing_launch_opens_data_collection():
    at = _run_home(entered=False)
    launch_button = next(button for button in at.button if "Launch platform" in button.label)
    launch_button.click().run()

    assert at.session_state["entered"] is True
    source = (APP / "components" / "landing.py").read_text(encoding="utf-8")
    assert 'st.switch_page("pages/1_Data_Collection.py")' in source


def test_no_page_renders_emoji():
    emoji = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\uFE0F]")
    for page in PAGES:
        at = _run_page(page)
        assert not at.exception, [e.message for e in at.exception]
        assert not emoji.search(_all_markdown(at)), page
    landing = _run_home(entered=False)
    assert not landing.exception, [e.message for e in landing.exception]
    assert not emoji.search(_all_markdown(landing)), "landing"
    for page in PAGES:
        at = _run_page(page, lang="ar")
        assert not at.exception, [e.message for e in at.exception]
        assert not emoji.search(_rendered_text(at)), f"{page} ar"
    landing_ar = _run_home(entered=False, lang="ar")
    assert not landing_ar.exception, [e.message for e in landing_ar.exception]
    assert not emoji.search(_rendered_text(landing_ar)), "landing ar"


def test_no_page_emits_simulated_or_ai_model_name():
    forbidden = re.compile(r"Simulated|openai/|groq|anthropic|claude|\bAI on\b|\bAI offline\b", re.IGNORECASE)
    for language in ("en", "ar"):
        for page in PAGES:
            at = _run_page(page, lang=language)
            assert not at.exception, [e.message for e in at.exception]
            assert not forbidden.search(_rendered_text(at)), f"{page} {language}"
        landing = _run_home(entered=False, lang=language)
        assert not landing.exception, [e.message for e in landing.exception]
        assert not forbidden.search(_rendered_text(landing)), f"landing {language}"


def test_unverified_label_is_not_visible_text():
    class TextAndTitles(HTMLParser):
        def __init__(self):
            super().__init__()
            self.text = []
            self.titles = []

        def handle_data(self, data):
            self.text.append(data)

        def handle_starttag(self, tag, attrs):
            self.titles.extend(value for name, value in attrs if name == "title" and value)

    at = _run_page("pages/4_CBAM_Intelligence.py")
    parser = TextAndTitles()
    parser.feed(_rendered_text(at))
    assert "From project brief — unverified" not in " ".join(parser.text)
    assert "From project brief — unverified" in parser.titles


def test_arabic_all_pages_load():
    for page in PAGES:
        at = _run_page(page, lang="ar")
        assert not at.exception, [e.message for e in at.exception]


def test_i18n_keys_and_placeholders_are_complete():
    from app.components.i18n import AR, EN

    assert EN.keys() == AR.keys()
    used = set()
    for source in APP.rglob("*.py"):
        if source.name == "i18n.py":
            continue
        used.update(re.findall(r"\bt\(\s*['\"]([^'\"]+)['\"]", source.read_text(encoding="utf-8")))
    assert used <= EN.keys(), sorted(used - EN.keys())
    formatter = Formatter()
    for key in used:
        en_fields = [name for _, name, _, _ in formatter.parse(EN[key]) if name]
        ar_fields = [name for _, name, _, _ in formatter.parse(AR[key]) if name]
        assert sorted(en_fields) == sorted(ar_fields), key


def test_sidebar_navigation_disabled():
    config = (APP.parent / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert re.search(r"\[client\]\s*showSidebarNavigation\s*=\s*false", config, re.IGNORECASE)


def test_language_toggle_and_reference_link_visibility():
    from app.components.layout import coordinator as get_coordinator

    overview = _run_page("Home.py")
    overview_text = _rendered_text(overview)
    assert "Reset plant" not in overview_text
    assert "Back to reference plant" not in overview_text
    assert "Use the reference plant data" not in overview_text

    data_default = _run_page("pages/1_Data_Collection.py")
    assert "Use the reference plant data" not in _rendered_text(data_default)

    active_data = _run_page("pages/1_Data_Collection.py", coordinator=get_coordinator())
    assert not active_data.exception, [e.message for e in active_data.exception]
    assert "Use the reference plant data" in _rendered_text(active_data)
    assert "Reset plant" not in _rendered_text(active_data)


def test_language_toggle_stays_selected_across_pages():
    at = _run_page("Home.py", lang="ar")
    assert at.radio[0].value == "عربي"
    for page in ("pages/1_Data_Collection.py", "pages/2_Carbon_Inventory.py"):
        at.switch_page(page).run()
        assert at.session_state["lang"] == "ar"
        assert at.radio[0].value == "عربي"


def test_ltr_helper_and_arabic_diagnosis_month_isolation():
    from app.components.i18n import ltr

    assert ltr("2026-07") == '<bdi dir="ltr">2026-07</bdi>'
    diagnosis = _run_page("pages/3_Diagnosis.py", lang="ar")
    assert not diagnosis.exception, [e.message for e in diagnosis.exception]
    assert '<bdi dir="ltr">2026-07</bdi>' in _all_markdown(diagnosis)


def test_quality_bar_single_category_has_label_and_legend(results):
    from app.components import charts

    figure = charts.quality_bar({"Actual": 1.0})
    assert figure.layout.showlegend is True
    assert figure.data[0].text[0] == "Actual · 100%"
    assert figure.data[0].x[0] == 100


def test_outside_bar_labels_are_not_clipped(results):
    import pandas as pd

    from app.components import charts

    figures = [
        charts.hbar(pd.DataFrame({"value": [100.0], "label": ["EAF"]}), "value", "label", "Test"),
        charts.pcf_stack(results.pcf),
        charts.before_after(["PCF HRC"], [100.0], [90.0], "PCF", "kg/t"),
        charts.benchmark_chart(results.analysis["benchmark"]["rows"], "HRC"),
        charts.cbam_compare(results.cbam["HRC"]),
        charts.cbam_waterfall(results.cbam["HRC"]),
        charts.macc_chart({"included": [{
            "x_start": 0.0, "reduction_t": 1.0, "cost_eur_per_t": 1.0, "name": "Measure",
        }]}),
    ]
    for figure in figures:
        assert all(trace.cliponaxis is False for trace in figure.data), figure


def test_cbam_page_shows_lever_and_highlights_supplier_item():
    at = _run_page("pages/4_CBAM_Intelligence.py")
    txt = _all_markdown(at)
    assert "Biggest remaining CBAM lever" in txt and 'class="cl-hl"' in txt
    assert "Annual exposure" not in txt


def test_reports_have_no_annual_cbam(results):
    from carbonlens.reporting import reports
    rep = reports.build(results, "cbam")
    cols = set(rep["tables"][0][1].columns)
    assert "annual_saving_eur" not in cols and "saving_eur_per_shipment" in cols
    assert "t of production" not in rep["narrative"]
