"""Explanation Agent — "Ask CarbonLens".

Deterministic first: the agent detects the question type and builds a factual answer from the
pipeline results (template). When the LLM is online it rewrites that answer conversationally, using
ONLY the compact JSON context + the template facts, and must cite the numbers and their data types.
"""
from __future__ import annotations

import calendar
import json
import re

from carbonlens.agents import llm
from carbonlens.agents.base import Agent, AgentOutput
from carbonlens.agents.context import compact_context

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
ARABIC_MONTHS = {
    "يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5, "يونيو": 6,
    "يوليو": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10,
    "نوفمبر": 11, "ديسمبر": 12,
}

# Context sections sent with each question, by detected intent (the facts block is always sent).
CTX_BASE = {"plant", "data_note", "kpis", "pcf_kg_per_t", "grid_factor"}
CTX_BY_INTENT = {"month": {"monthly", "hotspots", "anomalies"}, "cbam_saving": {"cbam", "readiness"},
                 "pcf": {"benchmark_t_per_t_crude_steel"}, "readiness": {"readiness", "cbam"}, "anomaly": {"anomalies", "monthly"},
                 "benchmark": {"benchmark_t_per_t_crude_steel"}, "options": {"top_options", "cbam"},
                 "overview": {"hotspots", "readiness", "cbam", "top_options"}}

SYSTEM = """You are the Explanation Agent of CarbonLens, a tool that prepares verifier-ready emissions data for Egyptian steel exporters facing the EU CBAM.
Rules:
- Use ONLY numbers that appear in the JSON context or in the FACTS block. Never compute new figures except simple differences/sums of given numbers, and never invent values.
- Cite the numbers you use with their units, and say which are Simulated, Estimated or 'From project brief — unverified'.
- CarbonLens is not a verifier and never states compliance. The EU importer (authorised CBAM declarant) is liable. Say 'readiness', never 'compliant'.
- Keep EPD/PCF (cradle-to-gate) and CBAM embedded emissions (direct) separate; do not compare values with different boundaries.
- Answer in plain business English, 80-200 words, short paragraphs or bullets. End with a line 'Numbers used:' listing them briefly."""


def _f(x, n=0):
    return f"{x:,.{n}f}"


class ExplanationAgent(Agent):
    name = "Explanation Agent"

    def __init__(self, results):
        super().__init__(results)
        self.ctx = compact_context(results)

    # ---------- intent + templates
    def _month_in(self, q: str) -> str | None:
        months = list(self.res.monthly.month)
        for word, month_number in ARABIC_MONTHS.items():
            if word in q:
                hit = [month for month in months if int(month[5:7]) == month_number]
                if hit:
                    return hit[0]
        for w in re.findall(r"[a-z]+", q.lower()):
            if w in MONTHS:
                hit = [m for m in months if int(m[5:7]) == MONTHS[w]]
                if hit:
                    return hit[0]
        m = re.search(r"\d{4}-\d{2}", q)
        return m.group(0) if m and m.group(0) in months else None

    def intent(self, q: str) -> str:
        s = q.lower()
        if any(word in s for word in ("تكلفة", "وفر", "توفير", "افتراضي", "فعلية", "فعلي")) and "cbam" in s:
            return "cbam_saving"
        if any(word in s for word in ("شهر", "أعلى", "اعلى", "ذروة", "لماذا")) or (
            "انبعاث" in s and self._month_in(q)
        ):
            return "month"
        if any(word in s for word in ("شذوذ", "غير معتاد", "استثناء")):
            return "anomaly"
        if any(word in s for word in ("جاهزية", "الأدلة", "الادلة", "تحقق")):
            return "readiness"
        if any(word in s for word in ("بصمة", "البصمة")):
            return "pcf"
        if any(word in s for word in ("مقارنة", "معيار")):
            return "benchmark"
        if any(word in s for word in ("توصية", "تقليل", "خفض", "تخفيض")):
            return "options"
        if "cbam" in s and any(w in s for w in ("save", "saving", "default", "actual", "cost", "pay", "exposure")):
            return "cbam_saving"
        if any(w in s for w in ("highest", "peak", "high", "why", "spike", "month")) and ("emission" in s or "month" in s or self._month_in(q)):
            return "month"
        if any(w in s for w in ("anomal", "unusual", "outlier")):
            return "anomaly"
        if "readiness" in s or "ready" in s or "evidence" in s or "verif" in s:
            return "readiness"
        if "pcf" in s or "footprint" in s or "per tonne" in s or "epd" in s:
            return "pcf"
        if "benchmark" in s or "worldsteel" in s or "compare" in s:
            return "benchmark"
        if any(w in s for w in ("reduce", "recommend", "option", "priorit", "lower", "cut")):
            return "options"
        if "cbam" in s:
            return "cbam_saving"
        return "overview"

    def _month(self, q: str) -> tuple[str, list[str]]:
        from carbonlens.analysis.hotspots import month_drivers
        h = self.res.analysis["hotspots"]
        mo = self._month_in(q) or h["highest_month_total"]
        d = month_drivers(self.res.emissions, self.res.monthly, mo)
        mrow = self.res.monthly.set_index("month").loc[mo]
        an = [f for f in self.res.analysis["anomalies"]["flags"] if f["month"] == mo]
        name = calendar.month_name[int(mo[5:7])]
        lead = (f"**{name} {mo[:4]}** has the highest on-site emissions (Scope 1+2) of the year"
                if mo == h["highest_month_total"] else f"**{name} {mo[:4]}**")
        txt = [f"{lead}: {_f(d['onsite_t'])} t CO2e vs an average month of {_f(d['avg_onsite_t'])} t ({d['delta_t']:+,.0f} t); "
               f"{_f(mrow.total_t)} t including Scope 3."]
        txt.append(f"- **Production effect: {d['production_effect_t']:+,.0f} t** — output was {_f(d['production_t'])} t, "
                   f"{d['production_change_pct']:+.1f}% vs the average month ({_f(d['avg_production_t'])} t).")
        txt.append(f"- **Intensity effect: {d['intensity_effect_t']:+,.0f} t** — on-site intensity {_f(d['intensity_kg_t'])} kg CO2e/t "
                   f"vs {_f(d['avg_intensity_kg_t'])} kg/t for the year ({d['intensity_kg_t'] - d['avg_intensity_kg_t']:+,.0f} kg/t).")
        if d["top_excess"] and d["top_excess"][0]["excess_t"] > 0:
            t = d["top_excess"][0]
            txt.append(f"- Largest excess source: {t['stage']} {t['source'].replace('_', ' ')} ({t['excess_t']:+,.0f} t above its annual intensity).")
        for f in an:
            txt.append(f"- ⚠ Anomaly: {f['stage']} {f['carrier'].replace('_', ' ')} intensity {f['intensity']:,.1f} {f['unit']} vs median "
                       f"{f['median_intensity']:,.1f} ({f['excess_pct']:+.0f}%): {'; '.join(f['reasons'])}. Check the meter/invoice.")
        if not an:
            oth = [f"{f['month']} ({f['stage']} {f['carrier'].replace('_', ' ')}, {f['excess_pct']:+.0f}%)" for f in self.res.analysis["anomalies"]["flags"]]
            if oth:
                txt.append(f"- No anomaly in this month. Intensity anomalies were flagged in: {', '.join(oth)} — see the Anomalies tab.")
        txt.append(f"*Data type: {mrow.data_type} (monthly activity data). Scope 2 uses grid factor {self.res.meta['grid_id']} "
                   f"({self.res.meta['grid_value']:.3f} kg/kWh, Review).*")
        nums = [f"{mo} total {_f(mrow.total_t)} t", f"production effect {d['production_effect_t']:+,.0f} t", f"intensity effect {d['intensity_effect_t']:+,.0f} t"]
        return "\n".join(txt), nums

    def _cbam(self) -> tuple[str, list[str]]:
        lines, nums = [], []
        for p, c in self.ctx["cbam"].items():
            lines.append(f"**{p} (CN {c['cn_code']})**: default values → **€{c['default']['cost_eur_per_t']:,.2f}/t**; "
                         f"actual data → **€{c['actual']['cost_eur_per_t']:,.2f}/t**; saving **€{c['saving_eur_per_t']:,.2f}/t** "
                         f"= **€{_f(c['saving_per_shipment_eur'])} per {_f(c['shipment_t'])} t shipment**.")
            nums += [f"{p} default €{c['default']['cost_eur_per_t']:.2f}/t", f"{p} actual €{c['actual']['cost_eur_per_t']:.2f}/t"]
        c = next(iter(self.ctx["cbam"].values()))
        lines.append("\nThe gap has two parts:")
        lines.append(f"1. **Emissions effect (+€{c['emissions_effect_eur_per_t']:,.2f}/t)** — default SEE {c['default']['see']} t CO2e/t "
                     f"(regulatory default incl. {c['markup']:.0%} mark-up) vs actual SEE {c['actual']['see']} t CO2e/t "
                     f"(on-site {c['actual']['onsite_direct']} + pellet precursor {c['actual']['pellet_emissions_tco2e_per_t_product']}).")
        lines.append(f"2. **Benchmark effect (€{c['benchmark_effect_eur_per_t']:,.2f}/t)** — defaults are paired with the BF-BOF route {c['default']['benchmark_route']} "
                     f"benchmark {c['default']['benchmark']}, actual data with the DRI-EAF chain {c['actual']['benchmark_chain']} "
                     "(Column A, route D), so free allocation is LOWER with actual data and partly offsets the saving.")
        pl = c["pellet_lever"]
        lines.append(f"\n💡 **Biggest remaining CBAM lever: supplier data for purchased pellets** (€{pl['cost_now_eur_per_t']:,.2f}/t → as low as "
                     f"~€{pl['cost_if_pellets_zero_eur_per_t']:,.2f}/t). Pellets are a CBAM precursor (Guidance 5D) and are now counted at the "
                     "'Other countries' default value; the floor assumes zero pellet emissions — the real value depends on the supplier's verified SEE "
                     "(readiness item G5.2 'Supplier emissions data').")
        lines.append(f"*Certificate price €{c['certificate_price_eur']} ({c['certificate_price_label (applies to the price only)']}). Actual SEE is a Calculated estimate from Simulated data, not a verified declaration. "
                     f"BCG reference €{c['bcg_reference']['verified']}/€{c['bcg_reference']['default']} per t ({c['bcg_reference']['label']}).*")
        return "\n".join(lines), nums + [f"pellet floor €{pl['cost_if_pellets_zero_eur_per_t']:.2f}/t"]
    def _pcf(self):
        lines = [f"**{p}: {_f(d['total'])} kg CO2e/t** (Scope 1 {_f(d['scope1'])}, Scope 2 {_f(d['scope2'])}, Scope 3 {_f(d['scope3'])}) — {d['boundary']}. Data type: {d['data_type']}."
                 for p, d in self.ctx["pcf_kg_per_t"].items()]
        lines.append("This is a cradle-to-gate footprint (EPD A1-A3 boundary). It is NOT the CBAM embedded-emissions figure, which covers direct emissions and precursors only.")
        return "\n".join(lines), [f"PCF {p} {_f(d['total'])} kg/t" for p, d in self.ctx["pcf_kg_per_t"].items()]

    def _readiness(self):
        r = self.ctx["readiness"]
        return (f"**CBAM Data Readiness: {r['score_pct']:.0f}%** — {r['label']}\nOpen items: " + "; ".join(r["gaps"][:8])
                + "\nCarbonLens prepares verifier-ready data; an accredited verifier and the EU importer remain responsible."), [f"readiness {r['score_pct']:.0f}%"]

    def _anomaly(self):
        fl = self.ctx["anomalies"]
        if not fl:
            return "No anomalies were flagged in the monthly energy intensities.", []
        lines = [f"- **{f['month']} {f['stage']} {f['carrier'].replace('_', ' ')}**: {f['intensity']:,.1f} {f['unit']} vs median {f['median_intensity']:,.1f} "
                 f"({f['excess_pct']:+.0f}%) — {'; '.join(f['reasons'])}" for f in fl]
        return "Flagged energy-intensity anomalies (Simulated data; the July and October cases are injected demo anomalies):\n" + "\n".join(lines), [f"{f['month']} {f['stage']}" for f in fl]

    def _benchmark(self):
        rows = [b for b in self.ctx["benchmark_t_per_t_crude_steel"]]
        lines = [f"- {b['product']} chain vs worldsteel {b['route']}: {b['plant']} vs {b['benchmark']} t CO2e/t crude steel" for b in rows if b["route"] in ("DRI-EAF", "Global average")]
        return ("Harmonised to the worldsteel boundary (per t crude steel, hot rolling and transport removed):\n" + "\n".join(lines)
                + "\nThe PCF itself cannot be compared directly with worldsteel — different boundary (the boundary guard blocks it)."), []

    def _options(self):
        lines = []
        for o in self.ctx["top_options"][:5]:
            es = "energy saving TO_VERIFY" if o["energy_saving_eur"] is None else f"energy €{_f(o['energy_saving_eur'])}/yr"
            cb = ", ".join(f"{p} €{v:,.2f}/t" for p, v in o["cbam_saving_eur_per_t"].items()) or "n/a"
            lines.append(f"{o['rank']}. **{o['name']}** — −{_f(o['reduction_tco2e_per_yr'])} t CO2e/yr, CBAM {cb}, {es} ({o['cost_status']})")
        return "Top-ranked options (savings Estimated; costs not sourced are marked TO_VERIFY):\n" + "\n".join(lines), []

    def _overview(self):
        k = self.ctx["kpis"]
        r = self.ctx.get("readiness", {})
        return (f"Total emissions {_f(k['total_tco2e']['value'])} t CO2e/yr (Scope 1 {_f(k['scope1']['value'])}, Scope 2 {_f(k['scope2']['value'])}, "
                f"Scope 3 {_f(k['scope3']['value'])}); readiness {r.get('score_pct', 0):.0f}%. Ask me about a month, the CBAM saving, the PCF, anomalies or reduction options."), []

    def template_answer(self, q: str) -> tuple[str, list[str], str]:
        it = self.intent(q)
        fn = {"month": lambda: self._month(q), "cbam_saving": self._cbam, "pcf": self._pcf, "readiness": self._readiness,
              "anomaly": self._anomaly, "benchmark": self._benchmark, "options": self._options, "overview": self._overview}[it]
        t, n = fn()
        return t, n, it

    def ask(self, question: str, history: list[dict] | None = None, lang: str = "en") -> AgentOutput:
        facts, nums, it = self.template_answer(question)
        if lang == "ar":
            from carbonlens.agents.explanation_ar import template_answer as arabic_template

            facts = arabic_template(self, question, it, nums)
        msgs = []
        for h in (history or [])[-4:]:
            if h.get("role") in ("user", "assistant") and h.get("content"):
                msgs.append({"role": h["role"], "content": h["content"]})
        keep = CTX_BASE | CTX_BY_INTENT.get(it, set())            # only the sections this question needs (smaller prompt)
        ctx = {k: v for k, v in self.ctx.items() if k in keep}
        prompt = (f"<context_json>\n{json.dumps(ctx, default=str, separators=(',', ':'))}\n</context_json>\n"
                  f"<facts intent=\"{it}\">\n{facts}\n</facts>\n"
                  f"Question: {question}")
        msgs.append({"role": "user", "content": prompt})
        system = SYSTEM
        if lang == "ar":
            system += (
                "\nAnswer in clear, concise Modern Standard Arabic. Keep all numbers, units and the terms "
                "CBAM, CO2e, Scope 1/2/3, PCF, HRC, and Rebar in Latin exactly as in the context. "
                "Do not state a compliance verdict. End with a line beginning exactly 'Numbers used:'."
            )
        ai = llm.complete(system, msgs)
        if ai:
            return AgentOutput(self.name, ai, mode="ai", numbers_used=nums, data={"intent": it, "facts": facts})
        return AgentOutput(self.name, facts, mode="template", numbers_used=nums, data={"intent": it})
