from carbonlens.analysis.anomaly import validate_uci
from carbonlens.config import cfg


def test_injected_anomalies_found(results):
    flags = {(f["month"][5:7], f["stage"], f["carrier"]) for f in results.analysis["anomalies"]["flags"]}
    for a in cfg("reference_plant")["simulation"]["anomalies"]:
        assert (f"{a['month']:02d}", a["stage"], a["carrier"]) in flags


def test_no_false_alarms_on_reference_plant(results):
    injected = {(f"{a['month']:02d}", a["stage"]) for a in cfg("reference_plant")["simulation"]["anomalies"]}
    others = [f for f in results.analysis["anomalies"]["flags"] if (f["month"][5:7], f["stage"]) not in injected]
    assert not others


def test_uci_validation_on_real_data():
    v = validate_uci()
    big = [c for c in v["curve"] if c["spike_factor"] >= 3.0][0]
    assert big["robust_z_recall"] >= 0.9 and big["robust_z_precision"] >= 0.9
    recalls = [c["robust_z_recall"] for c in v["curve"]]
    assert recalls == sorted(recalls)              # detection power grows with spike size


def test_whatif_baseline_equals_pipeline(results):
    from carbonlens.optimization.whatif import scenario
    s = scenario(results)
    for p, d in results.pcf.items():
        assert abs(s["pcf"][p]["value"] - d["value"]) < 1e-6
    for p, c in results.cbam.items():
        assert abs(s["cbam"][p]["cost_per_t"] - c["actual"]["cost_per_t"]) < 1e-6


def test_electricity_levers_do_not_change_cbam(results):
    from carbonlens.optimization.whatif import compare
    d = compare(results, {"grid_factor": 0.406})
    assert all(abs(v) < 1e-9 for v in d["delta"]["cbam_per_t"].values())
    assert all(v < 0 for v in d["delta"]["pcf"].values())


def test_macc_lbnl_included_generic_excluded(results):
    from carbonlens.optimization import macc
    opts = results.analysis["options"]
    m = macc.build(opts)
    inc = {i["option_id"] for i in m["included"]}
    assert len(inc) >= 4 and all(i.startswith("LBNL_") for i in inc)
    assert all(i["capex_source"].startswith("LBNL") for i in m["included"])
    # generic options have no cost source -> excluded, never invented
    gen = [o["option_id"] for o in opts if not o["option_id"].startswith("LBNL_")]
    assert {e["option_id"] for e in m["excluded"]} == set(gen)
    m2 = macc.build(opts, {"OPT_REHEAT_FURNACE": {"capex": 1e6, "lifetime": 15}})
    assert any(i["option_id"] == "OPT_REHEAT_FURNACE" and i["capex_source"] == "User input" for i in m2["included"])


def test_lbnl_conversion_and_sources():
    from carbonlens.config import ref, ref_table
    from carbonlens.optimization.lbnl import usd2010_to_eur2026
    t = ref_table("lbnl_measures")
    assert len(t) >= 16 and set(t.data_type) == {"Literature"}
    assert ref("LBNL_LADLE_CAPEX").value == 70000 and ref("LBNL_EAF_XFMR_SAVING").value == 11
    assert 1.0 < usd2010_to_eur2026() < 2.0
