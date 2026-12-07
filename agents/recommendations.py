"""Recommendation AI for iron & steel plants.

Pipeline for one approved factory dataset:

1. **Indicators** (deterministic): energy intensities, energy mix, emissions per
   tonne and hotspots from the engine, gap to the CBAM default and benchmark.
2. **Measure selection**: the fine-tuned model (config/models.json) proposes
   ARC measures from the same plant-profile format it was trained on. If no
   tuned model is active, or its output is invalid, the similar-plants
   recommender (k nearest ITAC training plants) is used and labelled as such.
3. **Savings estimate** (deterministic): for each measure, the median and
   inter-quartile fraction of the plant's electricity or gas that the measure
   saved in ITAC iron & steel assessments (training split) x this plant's
   consumption; then the engine re-runs with that reduction
   (``engine.optimization.evaluate_lever``) for emissions and CBAM cost.
   No estimate is produced when inputs or statistics are insufficient.
4. **Evidence**: passages from trusted documents (knowledge base) plus the
   ITAC statistics behind the estimate, each with a citation.
5. **Explanation**: why the measure fits this plant, assumptions, limitations.

The LLM never produces a number shown to the user.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from agents import engine_bridge
from agents.engine_bridge import EngineUnavailable
from finetune.arc_codes import load_arc_codes
from finetune.baselines import SimilarPlantRecommender
from finetune.formats import SYSTEM_INSTRUCTION, parse_output, render_profile
from finetune.itac_dataset import DERIVED_DIR, KWH_TO_GJ
from finetune.prepare import load_examples
from knowledge.kb import Evidence, KnowledgeBase


MIN_STAT_N = 5
MIN_EVIDENCE_SCORE = 0.12  # below this, lexical matches were judged noise on the current corpus
EVIDENCE_SOURCES = ["iea-2021-heavy-industry-efficiency", "nature-2025-steel-decarbonization"]

GENERAL_LIMITATIONS = [
    "Measure statistics come from U.S. DOE Industrial Assessment Center visits to iron & steel plants "
    "(mostly small and medium sites, 1982-2017 in the training split). Large integrated BF-BOF or DRI "
    "plants may see different savings.",
    "Savings ranges are the 25th-75th percentile of what assessors estimated at other plants, not a "
    "measurement at this plant. A site audit is needed before investment decisions.",
    "Emission and CBAM effects use the engine's reference data, whose status (e.g. ASSUMPTION/VERIFY) is "
    "listed in each calculation's audit trail.",
]


class Estimate(BaseModel):
    resource: str
    basis: str
    fraction_median: float
    fraction_p25: float
    fraction_p75: float
    statistic_n: int
    saved_median: float
    saved_p25: float
    saved_p75: float
    unit: str
    engine_effect: dict[str, Any] | None = None
    engine_effect_note: str | None = None


class RecommendedMeasure(BaseModel):
    rank: int
    arc_code: str
    measure: str
    category: str
    resource: str
    selected_by: str
    why: list[str] = Field(default_factory=list)
    estimate: Estimate | None = None
    estimate_unavailable_reason: str | None = None
    itac_evidence: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    evidence_note: str | None = None
    assumptions: list[str] = Field(default_factory=list)


class RecommendationReport(BaseModel):
    created_at: str
    factory: dict[str, Any]
    indicators: dict[str, Any]
    selection_method: str
    measures: list[RecommendedMeasure]
    limitations: list[str]
    notes: list[str] = Field(default_factory=list)


# --------------------------------------------------------------- profile

def factory_profile(approved: dict[str, Any], process_routes: list[str] | None = None,
                    extra: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[str]]:
    """Build the model's plant profile from approved data. Returns (profile, assumptions)."""
    extra = extra or {}
    assumptions: list[str] = []
    energy: dict[str, dict[str, Any]] = {}
    electricity = approved.get("electricity")
    if electricity and electricity.get("value") is not None:
        mwh = electricity["value"] / (1000 if (electricity.get("unit") or "").lower() == "kwh" else 1)
        energy["electricity"] = {"amount": mwh * 1000, "unit": "kWh", "gj": round(mwh * 1000 * KWH_TO_GJ, 1)}
    gas = approved.get("natural_gas")
    if gas and gas.get("value") is not None:
        entry: dict[str, Any] = {"amount": gas["value"], "unit": "m3", "gj": None}
        try:
            ncv = engine_bridge.emission_factor("natural_gas_ncv")  # TJ/m3
            entry["gj"] = round(gas["value"] * ncv["value"] * 1000, 1)
            assumptions.append(f"Gas energy content uses the engine's natural_gas_ncv = {ncv['value']} {ncv['unit']} "
                               f"({ncv['source_status']}).")
        except (EngineUnavailable, Exception):
            assumptions.append("Gas energy content unknown (engine reference not available); energy shares exclude gas.")
        energy["natural_gas"] = entry
    industry = extra.get("industry")
    if not industry:
        routes = set(process_routes or [])
        if routes & {"BF-BOF", "EAF", "DRI-EAF"}:
            industry = "Iron and steel mills and ferroalloy manufacturing (NAICS 331110)"
            assumptions.append(f"Industry inferred from documented process route(s): {', '.join(sorted(routes))}.")
        else:
            industry = "Iron and steel (sub-sector not stated)"
    products = extra.get("products")
    if not products and approved.get("cn_code"):
        try:
            row = engine_bridge.cn_row(str(approved["cn_code"]))
            products = row.get("description_official") or row.get("aggregated_goods_category")
        except (EngineUnavailable, Exception):
            products = f"CN {approved['cn_code']}"
    profile = {
        "industry": industry,
        "products": (products or "not stated")[:120],
        "employees": extra.get("employees"),
        "operating_hours_per_year": extra.get("operating_hours_per_year"),
        "energy": energy,
        "electricity_demand_kw_month": extra.get("electricity_demand_kw_month"),
        "process_routes": sorted(process_routes or []),
    }
    return profile, assumptions


# --------------------------------------------------------------- engine

def indicators(approved: dict[str, Any], include_indirect: bool) -> tuple[dict[str, Any], list[str]]:
    notes: list[str] = []
    out: dict[str, Any] = {}
    production = (approved.get("production") or {}).get("value")
    electricity = approved.get("electricity") or {}
    gas = approved.get("natural_gas") or {}
    if production:
        if electricity.get("value") is not None:
            mwh = electricity["value"] / (1000 if (electricity.get("unit") or "").lower() == "kwh" else 1)
            out["electricity_mwh_per_t"] = round(mwh / production, 4)
        if gas.get("value") is not None:
            out["natural_gas_m3_per_t"] = round(gas["value"] / production, 2)
    try:
        calc = engine_bridge.run(approved, include_indirect)
        if "blocked" in calc:
            notes.append(f"Engine blocked the calculation: {calc['blocked']}")
        else:
            out["calculation"] = calc
            out["vs_reference"] = engine_bridge.compare_to_reference(
                calc["emissions_per_tonne_actual"], calc["emissions_per_tonne_default"],
                engine_bridge.default_and_benchmark(str(approved["cn_code"]), int(approved.get("year", 2026)))["benchmark"])
        by_source = engine_bridge.emissions_by_source(approved)
        out["emissions_by_source_tco2"] = by_source
        out["hotspots"] = engine_bridge.hotspots(by_source, include_indirect=bool(electricity))
    except EngineUnavailable as error:
        notes.append(f"Emission indicators pending: {error}")
    except Exception as error:
        notes.append(f"Engine error while computing indicators: {error}")
    return out, notes


# --------------------------------------------------------------- recommender

class RecommendationAI:
    def __init__(self, kb: KnowledgeBase | None = None, provider: Any = None, model: str | None = None,
                 stats_path: Path = DERIVED_DIR / "measure_stats.json") -> None:
        self.arc = load_arc_codes()
        self.stats = json.loads(stats_path.read_text(encoding="utf-8"))
        self.knn = SimilarPlantRecommender(load_examples("train"))
        self.provider = provider
        self.model = model
        try:
            self.kb = kb or KnowledgeBase.load()
        except FileNotFoundError:
            self.kb = None

    @classmethod
    def from_registry(cls, **kwargs: Any) -> "RecommendationAI":
        """Use the active fine-tuned model when one is registered and the provider is configured."""
        from finetune import registry

        active = registry.active_model()
        if not active:
            return cls(**kwargs)
        try:
            from finetune.providers import get_provider

            return cls(provider=get_provider(active["provider"]), model=active["model"], **kwargs)
        except Exception:
            return cls(**kwargs)

    # selection -----------------------------------------------------------
    def select(self, profile: dict[str, Any], k: int) -> tuple[list[dict[str, Any]], str, list[str]]:
        notes: list[str] = []
        if self.provider is not None and self.model:
            try:
                parsed = parse_output(self.provider.generate(self.model, SYSTEM_INSTRUCTION, render_profile(profile)))
            except Exception as error:
                parsed = None
                notes.append(f"Fine-tuned model call failed ({error}); used the similar-plants recommender.")
            if parsed:
                chosen, seen = [], set()
                for rec in parsed.recommendations:
                    if rec.arc_code in self.arc and rec.arc_code not in seen:
                        seen.add(rec.arc_code)
                        entry = self.arc[rec.arc_code]
                        chosen.append({"arc_code": rec.arc_code, "measure": entry["description"],
                                       "category": " / ".join(p for p in (entry["category"], entry["subcategory"]) if p),
                                       "resource": rec.resource})
                    elif rec.arc_code not in self.arc:
                        notes.append(f"Model proposed unknown ARC code {rec.arc_code}; discarded.")
                if chosen:
                    return chosen[:k], f"fine_tuned_model:{self.model}", notes
            notes.append("Fine-tuned model output was not valid; used the similar-plants recommender.")
        else:
            notes.append("No fine-tuned model is active; measures come from the similar-plants recommender "
                         "(k nearest ITAC iron & steel plants).")
        return self.knn.recommend(profile, k), "similar_plants_knn", notes

    # estimate --------------------------------------------------------------
    def estimate(self, code: str, resource: str, approved: dict[str, Any],
                 include_indirect: bool) -> tuple[Estimate | None, str | None]:
        stats = self.stats.get(code) or {}
        resource_map = {"electricity": ("electricity", "electricity_fraction", "MWh"),
                        "natural_gas": ("natural_gas", "natural_gas_fraction", "m3")}
        if resource not in resource_map:
            return None, f"No deterministic estimate for resource '{resource}' (only electricity and natural gas)."
        field, key, unit = resource_map[resource]
        distribution = stats.get(key)
        if not distribution or distribution["n"] < MIN_STAT_N:
            return None, f"Fewer than {MIN_STAT_N} ITAC training cases quantify {resource} savings for ARC {code}."
        measured = approved.get(field) or {}
        if measured.get("value") is None:
            return None, f"This plant's {resource} consumption was not provided."
        amount = measured["value"]
        if field == "electricity" and (measured.get("unit") or "").lower() == "kwh":
            amount /= 1000
        estimate = Estimate(
            resource=resource,
            basis=f"ITAC iron & steel training split: measure saved {key.replace('_', ' ')} of plant use "
                  f"(n={distribution['n']})",
            fraction_median=distribution["median"], fraction_p25=distribution["p25"], fraction_p75=distribution["p75"],
            statistic_n=distribution["n"], unit=unit,
            saved_median=amount * distribution["median"], saved_p25=amount * distribution["p25"],
            saved_p75=amount * distribution["p75"],
        )
        lever = {"name": f"ARC {code} (median ITAC saving)", "field": field,
                 "reduction_pct": 100 * distribution["median"],
                 "source_status": "ESTIMATE - median of ITAC assessor estimates at other plants"}
        try:
            estimate.engine_effect = engine_bridge.evaluate_lever(
                approved, lever, include_indirect or field == "electricity")
            if field == "electricity" and not include_indirect:
                estimate.engine_effect_note = ("Shown with indirect emissions included so the electricity saving is "
                                               "visible; the CBAM cost in this run follows that setting.")
        except EngineUnavailable as error:
            estimate.engine_effect_note = f"Emission/CBAM effect pending: {error}"
        except Exception as error:
            estimate.engine_effect_note = f"Engine could not evaluate this lever: {error}"
        return estimate, None

    # evidence ----------------------------------------------------------------
    def evidence(self, measure: dict[str, Any]) -> list[Evidence]:
        if self.kb is None:
            return []
        query = f"{measure['measure']} {measure.get('category', '')} iron steel energy efficiency"
        return self.kb.search(query, k=2, source_ids=EVIDENCE_SOURCES, min_score=MIN_EVIDENCE_SCORE)

    def itac_evidence(self, code: str) -> str | None:
        s = self.stats.get(code)
        if not s:
            return None
        payback = s.get("payback_years")
        text = (f"ITAC (U.S. DOE Industrial Assessment Centers): recommended {s['recommended']} times in the "
                f"iron & steel training set; implemented by {100 * s['implementation_rate']:.0f}% of plants")
        if payback:
            text += f"; median simple payback {payback['median']:.1f} years (IQR {payback['p25']:.1f}-{payback['p75']:.1f})"
        return text + "."

    # main ------------------------------------------------------------------
    def recommend(self, approved: dict[str, Any], process_routes: list[str] | None = None,
                  extra: dict[str, Any] | None = None, include_indirect: bool = False,
                  k: int = 6) -> RecommendationReport:
        profile, assumptions = factory_profile(approved, process_routes, extra)
        indicator_values, notes = indicators(approved, include_indirect)
        candidates, method, select_notes = self.select(profile, k * 3)
        notes.extend(select_notes)
        selected = candidates[:k]
        added_for_hotspot: str | None = None
        hotspot_list = indicator_values.get("hotspots") or []
        if hotspot_list:
            top = hotspot_list[0]["source"]
            if not any(c.get("resource") == top for c in selected):
                extra_measure = next((c for c in candidates[k:] if c.get("resource") == top), None)
                if extra_measure:
                    selected.append(extra_measure)
                    added_for_hotspot = extra_measure["arc_code"]
                    notes.append(f"Added ARC {extra_measure['arc_code']} because {top.replace('_', ' ')} is the "
                                 "largest emission source and no other selected measure addresses it.")
        energy = profile["energy"]
        total_gj = sum(e["gj"] for e in energy.values() if e.get("gj"))

        measures: list[RecommendedMeasure] = []
        for rank, item in enumerate(selected, start=1):
            code = item["arc_code"]
            why: list[str] = []
            resource = item.get("resource", "other")
            if resource in energy and energy[resource].get("gj") and total_gj:
                why.append(f"Targets {resource.replace('_', ' ')}, {100 * energy[resource]['gj'] / total_gj:.0f}% "
                           "of this plant's documented energy use.")
            hot = {h["source"]: h for h in indicator_values.get("hotspots", [])}
            if resource in hot:
                why.append(f"{resource.replace('_', ' ')} causes {hot[resource]['share_pct']:.0f}% of the plant's "
                           "calculated emissions (engine).")
            if method == "similar_plants_knn" and item.get("support_assessments"):
                why.append(f"Recommended by assessment engineers at {len(item['support_assessments'])} of the "
                           f"{self.knn.neighbours} most similar ITAC iron & steel plants.")
            elif method.startswith("fine_tuned_model"):
                why.append("Proposed by the CarbonLens model fine-tuned on ITAC iron & steel assessments.")
            if code == added_for_hotspot:
                why.insert(0, "Added to cover the plant's largest emission source.")
            estimate, reason = self.estimate(code, resource, approved, include_indirect)
            found = self.evidence(item)
            measures.append(RecommendedMeasure(
                rank=rank, arc_code=code, measure=item["measure"], category=item.get("category", ""),
                resource=resource, selected_by=method, why=why, estimate=estimate,
                estimate_unavailable_reason=reason, itac_evidence=self.itac_evidence(code),
                evidence=found, assumptions=list(assumptions),
                evidence_note=None if found else (
                    "No passage in the trusted document set addresses this measure specifically; "
                    "support rests on the ITAC statistics." if self.kb else "Knowledge base not built."),
            ))
        return RecommendationReport(
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            factory={"profile": profile, "approved_input": approved},
            indicators=indicator_values, selection_method=method, measures=measures,
            limitations=GENERAL_LIMITATIONS, notes=notes,
        )
