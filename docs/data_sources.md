# Data sources

How raw sources become reference data, what each reference file contains, and what is still unverified.
Raw-file details (pages, sheets, gaps) are in [`data/INVENTORY.md`](../data/INVENTORY.md). Formula and rule decisions are in [`methodology.md`](methodology.md).

## Pipeline from raw to reference

```
data/raw/ (read-only)  --scripts/extract_reference.py-->  data/reference/*.csv
        |                     |  Excel: parsed cell by cell (sheet + row recorded)
        |                     |  PDF:   config/extraction_spec.yaml (page + anchor + expected value,
        |                     |         re-read from the PDF; mismatch = extraction fails)
        |                     |  config/cbam_rules.yaml cross-checked against Guidance 3 p115 / Guidance 4 p13
        +--> data/reference/raw_manifest.csv  (SHA-256 of every raw file, for the audit trail)
             data/reference/to_verify.csv     (every row not yet Verified)
```

Re-run after adding or replacing a raw file: `python scripts/extract_reference.py`. The output is deterministic: identical inputs give byte-identical CSVs.

## Metadata on every row

| Column | Meaning |
|---|---|
| `id` | Stable identifier used by the engine and the audit trail |
| `parameter`, `value`, `unit`, `period` | The quantity. `value` is blank only when the source has none (status TO_VERIFY or a documented "-") |
| `source_file` | Path under `data/raw/` |
| `source_location` | Page and table, or sheet + row + column, plus the matched source text |
| `data_type` | `Actual` (published plant/company data) · `Literature` (papers, regulatory and standard values) · `Calculated` (derived by formula) · `Estimated` (proxy or assumption, written down) · `Simulated` (synthetic) |
| `boundary` | `EPD_cradle_to_gate` · `CBAM_direct` · `CBAM_indirect` · `CBAM_total` · `Worldsteel_crude_steel` · `Installation` · `n/a` (prices, definitions) |
| `verification_status` | `Verified` (value confirmed against the source by the extractor) · `Review` (value confirmed, but its use or interpretation needs a human decision) · `TO_VERIFY` (no adequate source yet) |
| `notes` | Assumptions, cross-checks, usage limits |

`CBAM_total` (direct + indirect, for goods where indirect counts) and `n/a` were added to the boundary list in the brief because default values for cement and fertilisers include indirect emissions, and prices have no emission boundary. Boundaries are never mixed silently. The engine's boundary guard raises on any cross-boundary comparison without explicit harmonisation.

## Reference files

| File | Rows | Content | Sources |
|---|---|---|---|
| `ezz_targets.csv` | 18 | Ezz EPD GWP results (HRC 2,280 / Rebar 1,930 kg CO₂e/t A1-A3, A1/A2/A3 split, module D), plant energy 2023/2024, renewable share | EPD 0039 p8, p6 · EPD 0038 p8, p15, p17 · Sustainability Report 2024 p12 |
| `literature_intensities.csv` | 44 | DRI (MIDREX), EAF (3 charge scenarios), casting inventories; stage GWP split; Suer site inputs and grid sensitivity | Krekel 2026 Tables 2, 4–7 (p6, p8, p9) · Suer 2022 Tables 1, 3, 4 (p7–9) |
| `emission_factors.csv` | 29 | Fuel EFs and NCVs, carbonates, EAF electrodes/charge carbon, DRI/scrap carbon, CO₂/C ratio; Egypt grid factors (IFI CM/OM, EPD GaBi, CBAM Annex II placeholder) | Guidance 3 Annex D p139, p141, p142, p64 · IFI v3.2 `Dataset ` · EPD 0039 p6 · comms template cross-check |
| `cbam_default_values_egypt.csv` | 524 | Default values applicable to Egyptian production: Egypt sheet + "Other countries and territories" for codes Egypt lacks + Annex IV (precursors of unknown origin). Before mark-up | `cbam_default_values_2026.xlsx` (v2, Reg. 2026/1740) |
| `cbam_benchmarks.csv` | 2,465 | All CBAM benchmarks: Column A (process step) and Column B (whole chain) with route indicators (C)/(D)/(E)… | `cbam_benchmarks.xlsx` (Reg. 2025/2620) |
| `worldsteel_benchmarks.csv` | 10 | Route GHG intensity (BF-BOF 2.66, Scrap-EAF 0.71, DRI-EAF 1.66, global 2.18), global CO₂ and energy intensity, Egypt DRI/crude-steel output (context) | SI 2025 p5–6 · WSiF 2026 p6, p10 |
| `energy_tariffs_egypt.csv` | 15 | Household tariff brackets; derived cost-reflective price 2.74 EGP/kWh; **industrial electricity = Estimated proxy**; industrial gas = TO_VERIFY | EgyptERA 2026 statement p1–2 |
| `abatement_options.csv` | 6 | Reduction levers and the reference rows they act on. Capex/lifetime blank (TO_VERIFY) | evidence ids within the file |

## Values that are not from `data/raw`

| Value | Where | Label shown in UI |
|---|---|---|
| CBAM certificate prices 2026 (Q1 €75.36, Q2 €75.28, Q3 €82.32; Q4 pending) | `config/cbam_rules.yaml` → `certificate_price_eur_per_t` | "From project brief — unverified" |
| BCG validation (€24/t verified vs €228/t default, Egyptian DRI-EAF HRC) | `config/cbam_rules.yaml` → `validation_references` | "From project brief — unverified" |
| EGP/EUR exchange rate | `config/settings.yaml` → `currency` (null) | not used until supplied |

## Usage restrictions

- **CBAM default values and benchmarks**: informational copies; the legally valid values are those in the Implementing Regulations named in each workbook's `Overview`.
- **CBAM Annex II grid factors** are based on IEA data licensed for CBAM purposes only (Guidance 3 p114, fn 79). Non-commercial use only.
- **Literature intensities** describe German/European plants (Krekel, Suer). They are process references, not Egyptian plant data, and are never presented as Ezz data.
- **UCI Steel_industry_data.csv** (DAEWOO, Korea) is used only to validate anomaly detection.

## Open items

`data/reference/to_verify.csv` is regenerated on every extraction. It now also lists non-Verified **config** assumptions (inflation, location factor, LBNL lifetime, FX, energy prices, public capacity). Reference rows:

| id | Status | Why |
|---|---|---|
| `EG_GRID_IFI_OM` | Review | Interim Scope 2 factor (value verified; the choice needs sign-off) |
| ~~`EG_GRID_CBAM_ANNEXII`~~ | **Verified** | 0.387 t CO₂/MWh, Reg. 2025/2621 Annex II p2351 (added 2026-12-08) |
| `WS_EG_CRUDE_2025` | Review | WSiF p6 column header to confirm |
| `TARIFF_ECONOMIC_COST` | Review | Derived from the household table |
| `TARIFF_INDUSTRIAL_ELEC` | TO_VERIFY | Estimated proxy; no industrial tariff in `data/raw` |
| `TARIFF_INDUSTRIAL_NG` | TO_VERIFY | No source |
| `OPT_*` (6) | TO_VERIFY | Generic options: capex / lifetime not sourced (the LBNL measures are sourced separately) |
| `lbnl.lifetime_years`, `cost_conversion.*` | TO_VERIFY | LBNL MACC assumptions (config) |

## Sources added 2026-12-08

| Raw file | Used for | Reference output |
|---|---|---|
| `cbam/cbam_guidance_05d_iron_steel.pdf` (now the real **Guidance 5D, iron & steel**, 65 pp) | Pellets as a relevant precursor (p10 Table 2-1 fn 4, p24); total embedded emissions for purchased precursors (p46); indirect emissions of non-Annex-II goods count (p9); sinter benchmark 0.086 and chain SEFA example (p43 Table 4-6) | `config/cbam_rules.yaml` (precursor_chain → Verified), `cbam_regulation_checks.csv` (`G5D_BM_SINTER_EXAMPLE`) |
| `cbam/reg_2025_2621_default_values.pdf` (Implementing Reg. (EU) 2025/2621, 2,400 pp) | Annex II Egypt grid factor 0.387 (p2351); "Other countries" rows for 2601 12 00 (p2304), 7208 (p2310) and 7214 20 00 (p2313); Annex IV pellets 1.610 (p2364) | `emission_factors.csv` (`EG_GRID_CBAM_ANNEXII`), `cbam_regulation_checks.csv` (9 rows; each confirms a workbook DV row) |
| `literature/lbnl_iron_steel_energy_guide.pdf` (LBNL-4779E, Worrell et al., Oct 2010, 160 pp) | Capex and savings of EAF transformer (p99), ladle and tundish recuperators (p105), reheat-furnace recuperator (p110), NG expansion turbine (p59). US case studies, nominal 2010 USD | `lbnl_measures.csv` (16 rows, Literature) → `optimization/lbnl.py` → MACC |

Mark-up values in Reg. 2025/2621 are printed **truncated** to 3 decimals (e.g. 3.996 × 1.10 = 4.3956 is printed 4.395). The check therefore uses a tolerance of 0.001 for the `_2026MU` rows. The engine keeps the unrounded value (difference < €0.05/t).
