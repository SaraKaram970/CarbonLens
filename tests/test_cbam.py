import pytest

from carbonlens.engine import cbam
from carbonlens.pipeline import Overrides, run_pipeline


def test_default_value_lookup_longest_prefix():
    dv = cbam.lookup_default_value("7208 39 00")
    assert dv["applies_via"] == "other_countries" and dv["value"] == pytest.approx(4.049)
    assert cbam.lookup_default_value("7214 20 00")["value"] == pytest.approx(3.996)


def test_benchmarks_by_definition():
    assert cbam.benchmark("72083900", "B", "(C)")["value"] == pytest.approx(1.37)
    assert cbam.benchmark("72083900", "B", "(D)")["value"] == pytest.approx(0.481)
    assert cbam.benchmark("72083900", "A")["value"] == pytest.approx(0.044)


def test_markup_applied_once():
    assert cbam.markup(2026) == 0.10 and cbam.markup(2027) == 0.20 and cbam.markup(2031) == 0.30


def test_default_hrc_cost_reproduces_hand_calculation(results):
    c = results.cbam["HRC"]
    # (4.049 × 1.10 − 0.975 × 1.0 × 1.37) × 75.36 = 234.98 (methodology D5)
    assert c["default"]["cost_per_t"] == pytest.approx((4.049 * 1.10 - 0.975 * 1.37) * 75.36, abs=0.01)
    assert c["default"]["cost_per_t"] == pytest.approx(234.98, abs=0.01)


def test_actual_vs_default_decomposition(results):
    for c in results.cbam.values():
        assert c["actual"]["cost_per_t"] < c["default"]["cost_per_t"]
        d = c["drivers"]
        assert d["emissions_effect_per_t"] + d["benchmark_effect_per_t"] == pytest.approx(c["difference_per_t"], abs=1e-6)
        assert d["benchmark_effect_per_t"] < 0          # actual-data benchmark (DRI-EAF chain) is lower than (C)
        assert c["actual"]["see"] == pytest.approx(c["actual"]["direct_onsite"] + c["actual"]["precursor_emissions"])


def test_pellet_sensitivity_and_override():
    r = run_pipeline(overrides=Overrides(pellets_basis="annex_iv", price_override=100.0, run_analysis=False))
    c = r.cbam["HRC"]
    assert c["price"] == 100.0 and c["actual"]["pellets_basis"] == "annex_iv"
    assert c["actual"]["cost_per_t"] == pytest.approx(c["sensitivity"]["pellets_annex_iv_cost_per_t"])


def test_indirect_is_information_only(results):
    assert results.cbam["HRC"]["indirect_info"]["counts"] is False


def test_indirect_uses_cbam_annex_ii_factor(results):
    from carbonlens.config import ref
    r = ref("EG_GRID_CBAM_ANNEXII")
    assert r.value == pytest.approx(0.387) and r.verification_status == "Verified"
    assert results.cbam["HRC"]["indirect_info"]["grid_id"] == "EG_GRID_CBAM_ANNEXII"


def test_regulation_checks_confirm_default_values():
    from carbonlens.config import ref_table
    t = ref_table("cbam_regulation_checks")
    assert len(t) >= 9 and (t.verification_status == "Verified").all()
    assert set(t.checks) >= {"DV_OC_26011200", "DV_OC_7208", "DV_OC_72142000"}


def test_pellet_lever(results):
    c = results.cbam["HRC"]
    lv = c["pellet_lever"]
    assert lv["cost_floor_zero_pellets"] < lv["cost_now"] == pytest.approx(c["actual"]["cost_per_t"])
    assert lv["cost_floor_zero_pellets"] == pytest.approx(max(0, c["actual"]["direct_onsite"] - c["actual"]["sefa"]) * c["price"])
    # supplier value replaces the default for the precursor term (no mark-up on a supplier value)
    x = cbam.assess(cbam.CbamInputs("HRC", c["cn_code"], 2026, 10000, pellet_see_override=0.0),
                    c["actual"]["direct_onsite"], 0.0, {k: c["actual"]["chain"][k] for k in ("cs_per_t", "dri_per_cs", "pellets_per_dri")})
    assert x["actual"]["cost_per_t"] == pytest.approx(lv["cost_floor_zero_pellets"])
    assert x["actual"]["pellets_basis"] == "supplier_actual"


def test_default_shipment_is_10000_t(results):
    assert results.cbam["HRC"]["tonnes"] == 10000
    assert results.cbam["HRC"]["difference_per_shipment"] == pytest.approx(results.cbam["HRC"]["difference_per_t"] * 10000)
