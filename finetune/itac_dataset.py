"""Build the supervised fine-tuning dataset from the ITAC database.

Why ITAC
--------
The U.S. DOE Industrial (Training and) Assessment Centers database
(data/training/ITAC_Database_*.xlsx, https://itac.university/download) holds,
for each plant visited, its measured energy use (ASSESS sheet) and the
measures the assessment engineers recommended for that plant, with the
energy they estimated it would save and whether the plant implemented it
(RECC sheet). Those recommendations are real expert labels, so no label is
written by us or by an LLM.

The learning task
-----------------
Input: an iron & steel plant's energy profile (industry, products, hours,
energy use by carrier in GJ, energy mix).
Output (JSON): the energy-management measures (ARC 2.x codes, with the
official ARC description and category) the engineers recommended for that
plant, ranked by the engineers' estimated annual cost saving.

What is deliberately NOT in the output
--------------------------------------
* Savings numbers: estimated by deterministic Python from training-split
  statistics (see ``measure_stats``), never by the model.
* Rationales: the database contains none, so none are invented.

Leakage control
---------------
Plants can be visited more than once. Assessments are grouped by
(state, products, industry code); a group goes wholly into one split. The
test split is every group whose latest visit is in or after
``TEST_FROM_FY`` (a time-based hold-out); validation is a stable hash-based
10% of the remaining groups. Statistics and the fallback recommender use the
training split only.
"""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import statistics
from typing import Any, Iterator

from pydantic import BaseModel

from finetune.arc_codes import format_code, load_arc_codes


ROOT = Path(__file__).resolve().parents[1]
ITAC_GLOB = "ITAC_Database_*.xlsx"
TRAINING_DIR = ROOT / "data" / "training"
DERIVED_DIR = TRAINING_DIR / "derived"
TEST_FROM_FY = 2018
VALIDATION_SHARE = 0.10
MAX_TARGETS = 8
MIN_TARGETS = 2

KWH_TO_GJ = 0.0036
MMBTU_TO_GJ = 1.055056

# Standard SIC / NAICS titles for the iron & steel codes selected below.
INDUSTRY_TITLES = {
    "331110": "Iron and steel mills and ferroalloy manufacturing",
    "331111": "Iron and steel mills",
    "331112": "Electrometallurgical ferroalloy product manufacturing",
    "331210": "Iron and steel pipe and tube manufacturing from purchased steel",
    "331221": "Rolled steel shape manufacturing",
    "331222": "Steel wire drawing",
    "331511": "Iron foundries",
    "331512": "Steel investment foundries",
    "331513": "Steel foundries (except investment)",
    "3312": "Steel works, blast furnaces and rolling mills",
    "3313": "Electrometallurgical products",
    "3315": "Steel wiredrawing and steel nails and spikes",
    "3316": "Cold-rolled steel sheet, strip and bars",
    "3317": "Steel pipe and tubes",
    "3321": "Gray and ductile iron foundries",
    "3322": "Malleable iron foundries",
    "3324": "Steel investment foundries",
    "3325": "Steel foundries, not elsewhere classified",
}
_SIC_STEEL = {3312, 3313, 3315, 3316, 3317, 3321, 3322, 3324, 3325}

# ASSESS energy columns: (column prefix, carrier name, unit, GJ factor)
CARRIERS = [
    ("EC", "electricity", "kWh", KWH_TO_GJ),
    ("E2", "natural_gas", "MMBtu", MMBTU_TO_GJ),
    ("E3", "lpg", "MMBtu", MMBTU_TO_GJ),
    ("E4", "fuel_oil_1", "MMBtu", MMBTU_TO_GJ),
    ("E5", "fuel_oil_2", "MMBtu", MMBTU_TO_GJ),
    ("E6", "fuel_oil_4", "MMBtu", MMBTU_TO_GJ),
    ("E7", "fuel_oil_6", "MMBtu", MMBTU_TO_GJ),
    ("E8", "coal", "MMBtu", MMBTU_TO_GJ),
    ("E11", "other_gas", "MMBtu", MMBTU_TO_GJ),
    ("E12", "other_energy", "MMBtu", MMBTU_TO_GJ),
]
# RECC resource codes. EC/E1 conserved units are kWh and E2 MMBtu: checked
# against plant usage (median conserved/usage ~1% and ~3%).
RESOURCES = {"EC": "electricity", "E1": "electricity", "ED": "electricity_demand", "EF": "electricity_fees",
             "E2": "natural_gas", "E3": "lpg", "E4": "fuel_oil", "E5": "fuel_oil", "E6": "fuel_oil",
             "E7": "fuel_oil", "E8": "coal", "E11": "other_gas", "E12": "other_energy"}


class Example(BaseModel):
    id: str
    fy: int | None
    group: str
    split: str = ""
    profile: dict[str, Any]
    target: list[dict[str, Any]]


# ------------------------------------------------------------------ loading

def find_itac_file() -> Path:
    files = sorted(TRAINING_DIR.glob(ITAC_GLOB))
    if not files:
        raise FileNotFoundError(f"No {ITAC_GLOB} in {TRAINING_DIR}.")
    return files[-1]


def _sheet_rows(path: Path, sheet: str) -> Iterator[dict[str, Any]]:
    import openpyxl

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook[sheet].iter_rows(values_only=True)
        header = [str(h) for h in next(rows)]
        for row in rows:
            yield dict(zip(header, row))
    finally:
        workbook.close()


def is_iron_steel(row: dict[str, Any]) -> bool:
    naics = str(row.get("NAICS") or "").strip()
    if naics and naics != "None":
        return naics[:4] in ("3311", "3312") or naics[:5] == "33151"
    try:
        return int(row.get("SIC") or 0) in _SIC_STEEL
    except (TypeError, ValueError):
        return False


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def industry_title(row: dict[str, Any]) -> str:
    naics = str(row.get("NAICS") or "").strip()
    for key in (naics, naics[:4]):
        if key in INDUSTRY_TITLES:
            return f"{INDUSTRY_TITLES[key]} (NAICS {naics})"
    sic = str(row.get("SIC") or "")
    return f"{INDUSTRY_TITLES.get(sic, 'Iron and steel')} (SIC {sic})"


def build_profile(row: dict[str, Any]) -> dict[str, Any]:
    """Plant profile from an ASSESS row. Identifiers (ID, centre, state, year) are excluded."""
    energy: dict[str, dict[str, float]] = {}
    for prefix, name, unit, factor in CARRIERS:
        usage = _num(row.get(f"{prefix}_plant_usage"))
        if usage:
            energy[name] = {"amount": usage, "unit": unit, "gj": round(usage * factor, 1)}
    profile = {
        "industry": industry_title(row),
        "products": re.sub(r"\s+", " ", str(row.get("PRODUCTS") or "not stated")).strip()[:120],
        "employees": _num(row.get("EMPLOYEES")),
        "operating_hours_per_year": _num(row.get("PRODHOURS")),
        "energy": energy,
        "electricity_demand_kw_month": _num(row.get("ED_plant_usage")),
    }
    return profile


def _group_key(row: dict[str, Any]) -> str:
    products = re.sub(r"[^a-z0-9]+", " ", str(row.get("PRODUCTS") or "").lower()).strip()
    raw = f"{row.get('STATE')}|{products}|{row.get('NAICS') or row.get('SIC')}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def load_itac(path: Path | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Return iron & steel assessments by ID and their recommendations by assessment ID."""
    path = path or find_itac_file()
    assessments = {row["ID"]: row for row in _sheet_rows(path, "ASSESS") if is_iron_steel(row)}
    recommendations: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in _sheet_rows(path, "RECC"):
        if row.get("ID") in assessments:
            recommendations[row["ID"]].append(row)
    return assessments, recommendations


# ------------------------------------------------------------------ targets

def _annual_saving(rec: dict[str, Any]) -> float:
    return sum(_num(rec.get(k)) or 0.0 for k in ("PSAVED", "SSAVED", "TSAVED", "QSAVED"))


def build_target(recs: list[dict[str, Any]], arc: dict[str, dict[str, str]],
                 stats: dict[str, int]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    for rec in recs:
        code = format_code(rec.get("ARC2"))
        if code is None:
            stats["invalid_code"] += 1
            continue
        if not code.startswith("2."):
            stats["non_energy"] += 1
            continue
        if code not in arc:
            stats["code_not_in_arc_list"] += 1
            continue
        saving = _annual_saving(rec)
        if code not in best or saving > best[code]["_saving"]:
            entry = arc[code]
            best[code] = {
                "arc_code": code,
                "measure": entry["description"],
                "category": " / ".join(p for p in (entry["category"], entry["subcategory"]) if p),
                "resource": RESOURCES.get(str(rec.get("PSOURCCODE")), "other"),
                "_saving": saving,
            }
    ranked = sorted(best.values(), key=lambda e: -e["_saving"])[:MAX_TARGETS]
    for entry in ranked:
        entry.pop("_saving")
    return ranked


# ------------------------------------------------------------------- splits

def _hash_share(key: str) -> float:
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def assign_splits(examples: list[Example]) -> None:
    latest: dict[str, int] = defaultdict(int)
    for ex in examples:
        latest[ex.group] = max(latest[ex.group], ex.fy or 0)
    for ex in examples:
        if latest[ex.group] >= TEST_FROM_FY:
            ex.split = "test"
        elif _hash_share(ex.group) < VALIDATION_SHARE:
            ex.split = "validation"
        else:
            ex.split = "train"


# --------------------------------------------------------- measure statistics

def measure_stats(examples: list[Example], assessments: dict[str, dict[str, Any]],
                  recommendations: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Per-ARC savings statistics from the TRAINING split only.

    ``fraction`` = energy conserved by the measure / the plant's annual use of
    that carrier (EC/E1 vs EC_plant_usage in kWh; E2 vs E2_plant_usage in MMBtu).
    Ratios above 1 are data errors and are dropped.
    """
    train_ids = {ex.id for ex in examples if ex.split == "train"}
    acc: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for aid in train_ids:
        plant = assessments[aid]
        for rec in recommendations.get(aid, []):
            code = format_code(rec.get("ARC2"))
            if not code or not code.startswith("2."):
                continue
            counts[code]["recommended"] += 1
            if rec.get("IMPSTATUS") == "I":
                counts[code]["implemented"] += 1
            payback = _num(rec.get("PAYBACK"))
            if payback is not None:
                acc[code]["payback_years"].append(payback)
            for slot in ("P", "S", "T", "Q"):
                source = str(rec.get(f"{slot}SOURCCODE") or "")
                conserved = _num(rec.get(f"{slot}CONSERVED"))
                if conserved is None:
                    continue
                if source in ("EC", "E1"):
                    usage = _num(plant.get("EC_plant_usage"))
                    key = "electricity_fraction"
                elif source == "E2":
                    usage = _num(plant.get("E2_plant_usage"))
                    key = "natural_gas_fraction"
                else:
                    continue
                if usage and conserved / usage <= 1:
                    acc[code][key].append(conserved / usage)

    def describe(values: list[float]) -> dict[str, float] | None:
        if len(values) < 3:
            return None
        q = statistics.quantiles(values, n=4)
        return {"n": len(values), "median": statistics.median(values), "p25": q[0], "p75": q[2]}

    out: dict[str, Any] = {}
    for code, count in counts.items():
        out[code] = {
            "recommended": count["recommended"],
            "implemented": count["implemented"],
            "implementation_rate": round(count["implemented"] / count["recommended"], 3),
            "electricity_fraction": describe(acc[code]["electricity_fraction"]),
            "natural_gas_fraction": describe(acc[code]["natural_gas_fraction"]),
            "payback_years": describe(acc[code]["payback_years"]),
        }
    return out


# -------------------------------------------------------------------- build

def build_examples(path: Path | None = None) -> tuple[list[Example], dict[str, Any]]:
    arc = load_arc_codes()
    assessments, recommendations = load_itac(path)
    stats: dict[str, int] = defaultdict(int)
    stats["iron_steel_assessments"] = len(assessments)
    examples: list[Example] = []
    seen_inputs: set[str] = set()
    for aid, row in assessments.items():
        profile = build_profile(row)
        if "electricity" not in profile["energy"]:
            stats["skipped_no_electricity"] += 1
            continue
        target = build_target(recommendations.get(aid, []), arc, stats)
        if len(target) < MIN_TARGETS:
            stats["skipped_too_few_energy_measures"] += 1
            continue
        fingerprint = json.dumps(profile, sort_keys=True)
        if fingerprint in seen_inputs:
            stats["skipped_duplicate_input"] += 1
            continue
        seen_inputs.add(fingerprint)
        fy = row.get("FY")
        examples.append(Example(id=str(aid), fy=int(fy) if fy else None, group=_group_key(row),
                                profile=profile, target=target))
    assign_splits(examples)
    for ex in examples:
        stats[f"split_{ex.split}"] += 1
    stats_out = measure_stats(examples, assessments, recommendations)
    return examples, {"build_stats": dict(stats), "measure_stats": stats_out}
