import json

from finetune.arc_codes import format_code
from finetune.baselines import PopularityRecommender, SimilarPlantRecommender, subsector
from finetune.formats import parse_output, render_profile, to_vertex
from finetune.itac_dataset import Example, assign_splits, build_target
from finetune import validate_dataset


ARC = {
    "2.2414": {"description": "USE WASTE HEAT FROM HOT FLUE GASES TO PREHEAT", "category": "Thermal Systems",
               "subcategory": "HEAT RECOVERY", "group": ""},
    "2.4236": {"description": "ELIMINATE LEAKS IN INERT GAS AND COMPRESSED AIR LINES/ VALVES",
               "category": "Motor Systems", "subcategory": "AIR COMPRESSORS", "group": ""},
}
PROFILE = {"industry": "Steel foundries (except investment) (NAICS 331513)", "products": "castings",
           "employees": 80, "operating_hours_per_year": 4000,
           "energy": {"electricity": {"amount": 1e6, "unit": "kWh", "gj": 3600.0},
                      "natural_gas": {"amount": 5000, "unit": "MMBtu", "gj": 5275.3}}}


def test_format_code_restores_trailing_zero():
    assert format_code(2.411) == "2.4110"
    assert format_code(2.7142) == "2.7142"
    assert format_code(2) is None and format_code("x") is None


def test_target_uses_official_text_and_ranks_by_saving():
    from collections import defaultdict
    stats = defaultdict(int)
    recs = [{"ARC2": 2.4236, "PSOURCCODE": "EC", "PSAVED": 100},
            {"ARC2": 2.2414, "PSOURCCODE": "E2", "PSAVED": 900},
            {"ARC2": 3.1191, "PSOURCCODE": "W1", "PSAVED": 5000},   # non-energy: excluded
            {"ARC2": 2.9999, "PSOURCCODE": "EC", "PSAVED": 50}]     # not in ARC list: excluded
    target = build_target(recs, ARC, stats)
    assert [t["arc_code"] for t in target] == ["2.2414", "2.4236"]
    assert target[0]["measure"] == ARC["2.2414"]["description"] and target[0]["resource"] == "natural_gas"
    assert stats["non_energy"] == 1 and stats["code_not_in_arc_list"] == 1


def test_splits_keep_groups_together_and_hold_out_recent_years():
    examples = [Example(id=f"A{i}", fy=fy, group=g, profile=PROFILE, target=[])
                for i, (fy, g) in enumerate([(2000, "g1"), (2019, "g1"), (2001, "g2"), (2005, "g3")])]
    assign_splits(examples)
    split = {e.id: e.split for e in examples}
    assert split["A0"] == split["A1"] == "test"   # same plant, latest visit is recent
    assert split["A2"] in ("train", "validation") and split["A3"] in ("train", "validation")


def test_vertex_line_roundtrip_and_render():
    target = [{"arc_code": "2.2414", "measure": "X", "category": "Y", "resource": "natural_gas"}]
    line = to_vertex(PROFILE, target)
    assert [c["role"] for c in line["contents"]] == ["user", "model"]
    assert "natural gas: 5,000 MMBtu" in render_profile(PROFILE)
    assert parse_output(line["contents"][1]["parts"][0]["text"]).recommendations[0].arc_code == "2.2414"
    assert parse_output("```json\n" + json.dumps({"recommendations": []}) + "\n```") is not None
    assert parse_output("Sure! Here are some ideas") is None


def test_validator_catches_bad_lines_and_leakage(tmp_path, monkeypatch):
    monkeypatch.setattr(validate_dataset, "load_arc_codes", lambda: ARC)
    good = to_vertex(PROFILE, [{"arc_code": "2.2414", "measure": "X"}])
    bad_role = {"contents": [{"role": "assistant", "parts": [{"text": "hi"}]}, {"role": "model", "parts": [{"text": "{}"}]}]}
    unknown = to_vertex(PROFILE | {"products": "wire"}, [{"arc_code": "2.1111", "measure": "X"}])
    train = tmp_path / "train.jsonl"
    train.write_text("\n".join(json.dumps(x) for x in (good, bad_role, unknown)) + "\nnot json\n", encoding="utf-8")
    validation = tmp_path / "validation.jsonl"
    validation.write_text(json.dumps(good) + "\n", encoding="utf-8")
    report = validate_dataset.validate_splits({"train": train, "validation": validation})
    errors = " ".join(report["splits"]["train"]["errors"])
    assert not report["ok"]
    assert "roles" in errors and "unknown ARC" in errors and "invalid JSON" in errors and "only 4" in errors
    assert report["leakage"]


def test_baselines_are_traceable():
    train = [Example(id=f"T{i}", fy=2000, group=f"g{i}", split="train",
                     profile=PROFILE, target=[{"arc_code": "2.4236", "measure": "leaks", "resource": "electricity"}])
             for i in range(5)]
    assert PopularityRecommender(train).recommend(PROFILE, 3)[0]["arc_code"] == "2.4236"
    top = SimilarPlantRecommender(train, neighbours=3).recommend(PROFILE, 3)[0]
    assert top["arc_code"] == "2.4236" and len(top["support_assessments"]) == 3
    assert subsector(PROFILE["industry"]) == "foundry"
