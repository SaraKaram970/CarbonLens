import json

import pytest

from agents import engine_bridge, recommendations
from agents.engine_bridge import EngineUnavailable
from agents.recommendations import RecommendationAI
from finetune.itac_dataset import Example
from knowledge.kb import Chunk, KnowledgeBase


PROFILE = {"industry": "Iron and steel mills (NAICS 331110)", "products": "billets", "employees": 300,
           "operating_hours_per_year": 8000,
           "energy": {"electricity": {"amount": 5e7, "unit": "kWh", "gj": 180000.0},
                      "natural_gas": {"amount": 1e5, "unit": "MMBtu", "gj": 105505.6}}}
STATS = {
    "2.4236": {"recommended": 40, "implemented": 30, "implementation_rate": 0.75,
               "electricity_fraction": {"n": 40, "median": 0.01, "p25": 0.005, "p75": 0.02},
               "natural_gas_fraction": None, "payback_years": {"n": 30, "median": 0.3, "p25": 0.1, "p75": 0.5}},
    "2.2414": {"recommended": 3, "implemented": 1, "implementation_rate": 0.33,
               "electricity_fraction": None, "natural_gas_fraction": {"n": 3, "median": 0.05, "p25": 0.02, "p75": 0.1},
               "payback_years": None},
}
APPROVED = {"cn_code": "7208", "production": {"value": 100000.0, "unit": "t"},
            "natural_gas": {"value": 1.0e7, "unit": "m3"}, "electricity": {"value": 50000.0, "unit": "MWh"},
            "year": 2026}


@pytest.fixture()
def ai(tmp_path, monkeypatch):
    stats = tmp_path / "stats.json"
    stats.write_text(json.dumps(STATS), encoding="utf-8")
    train = [Example(id=f"T{i}", fy=2000, group=f"g{i}", split="train", profile=PROFILE,
                     target=[{"arc_code": "2.4236", "measure": "ELIMINATE LEAKS", "category": "Motor Systems",
                              "resource": "electricity"},
                             {"arc_code": "2.2414", "measure": "USE WASTE HEAT", "category": "Thermal Systems",
                              "resource": "natural_gas"}]) for i in range(6)]
    monkeypatch.setattr(recommendations, "load_examples", lambda split: train)
    monkeypatch.setattr(recommendations, "load_arc_codes", lambda: {})
    kb = KnowledgeBase([Chunk(id="c1", source_id="iea-2021-heavy-industry-efficiency", title="IEA", publisher="IEA",
                              licence="CC BY 4.0", file="iea.pdf", page=4,
                              text="Compressed air leaks waste electricity in steel plants; eliminating leaks is "
                                   "a low cost energy efficiency measure."),
                        Chunk(id="c2", source_id="iea-2021-heavy-industry-efficiency", title="IEA", publisher="IEA",
                              licence="CC BY 4.0", file="iea.pdf", page=9,
                              text="Blast furnace top gas recovery turbines generate electricity from pressure.")])
    return RecommendationAI(kb=kb, stats_path=stats)


def _unavailable(*_, **__):
    raise EngineUnavailable("engine not merged")


def test_without_engine_estimates_energy_but_not_emissions(ai, monkeypatch):
    for name in ("run", "emissions_by_source", "evaluate_lever", "emission_factor", "cn_row"):
        monkeypatch.setattr(engine_bridge, name, _unavailable)
    report = ai.recommend(APPROVED, process_routes=["EAF"], k=2)
    assert report.selection_method == "similar_plants_knn"
    leaks = next(m for m in report.measures if m.arc_code == "2.4236")
    assert leaks.estimate.saved_median == pytest.approx(500.0)          # 1% of 50,000 MWh
    assert (leaks.estimate.saved_p25, leaks.estimate.saved_p75) == pytest.approx((250.0, 1000.0))
    assert "pending" in leaks.estimate.engine_effect_note
    assert leaks.evidence and leaks.evidence[0].citation.startswith("IEA")
    heat = next(m for m in report.measures if m.arc_code == "2.2414")
    assert heat.estimate is None and "Fewer than" in heat.estimate_unavailable_reason  # n=3 < 5
    assert any("pending" in n for n in report.notes)


def test_engine_effect_uses_engine_lever(ai, monkeypatch):
    seen = {}

    def lever(approved, spec, include_indirect):
        seen.update(spec)
        return {"saving_per_tonne_eur": 1.0}

    for name in ("run", "emissions_by_source", "emission_factor", "cn_row"):
        monkeypatch.setattr(engine_bridge, name, _unavailable)
    monkeypatch.setattr(engine_bridge, "evaluate_lever", lever)
    report = ai.recommend(APPROVED, k=1)
    assert report.measures[0].estimate.engine_effect == {"saving_per_tonne_eur": 1.0}
    assert seen["field"] == "electricity" and seen["reduction_pct"] == pytest.approx(1.0)


def test_invalid_model_output_falls_back(ai, monkeypatch):
    for name in ("run", "emissions_by_source", "evaluate_lever", "emission_factor", "cn_row"):
        monkeypatch.setattr(engine_bridge, name, _unavailable)

    class Provider:
        def generate(self, *args, **kwargs):
            return "I recommend LED lighting."

    ai.provider, ai.model = Provider(), "endpoints/123"
    report = ai.recommend(APPROVED, k=2)
    assert report.selection_method == "similar_plants_knn"
    assert any("not valid" in n for n in report.notes)
