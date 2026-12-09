# Methodology

Every formula and rule used by CarbonLens, with its source. Sources are files in `data/raw/`. Page numbers are 1-based PDF page indices.
Formulas for Scope 1/2/3, PCF, calibration and the BCG validation result are added in Phase 3.

---

## CBAM decision record

### D1 — Default values for Egyptian HRC and rebar come from "Other countries and territories"

**Search performed** (by CN code, not product name): every row of sheet `Egypt` in `cbam/cbam_default_values_2026.xlsx` whose column A is a CN code (r4–r74). Codes matching 7208, 7211, 7213 or 7214, with or without spaces: **none**.
The Egypt "Iron and steel" section (r69) contains only ferro-alloys:

| Row | CN | Description | Direct | Indirect | Total | Route |
|---|---|---|---|---|---|---|
| r70 | 7202 11 | Ferro-manganese, > 2 % C | 1,690 | N/A | 1,690 | |
| r71 | 7202 19 | Ferro-manganese, ≤ 2 % C | - | N/A | - | |
| r72 | 7202 41 | Ferro-chromium, > 4 % C | 2,350 | N/A | 2,350 | |
| r73 | 7202 49 | Ferro-chromium, ≤ 4 % C | - | N/A | - | |
| r74 | 7202 60 00 | Ferro-nickel | 3,480 | N/A | 3,480 | |

**Rule** (Guidance 3, p114): *"Where the CBAM good is not explicitly listed for the country of production in Annex I or where it is listed but the relevant field shows a '-', CBAM declarants have to use the default values from the table 'Other countries and territories' in Annex I."* Annex IV is only for precursors whose country of production is unknown (same page).

**Values used** (sheet `_Other Countries and Territorie`, t CO₂e/t good, before mark-up):

| Row | CN | Description (abridged) | Direct | Indirect | Total | Route |
|---|---|---|---|---|---|---|
| r101 | 7208 | Flat-rolled, width ≥ 600 mm, hot-rolled | 4,049 | N/A | **4,049** | (C) |
| r107 | 7211 19 00 | Flat-rolled, width < 600 mm, simply hot-rolled, < 4.75 mm | 4,049 | N/A | 4,049 | |
| r112 | 7213 | Bars and rods, hot-rolled, irregularly wound coils | 3,996 | N/A | **3,996** | (C) |
| r115 | 7214 20 00 | Bars and rods with indentations, ribs… (rebar) | 3,996 | N/A | **3,996** | (C) |

Status: rule **Verified** (Guidance 3 p114); values **Verified** against the workbook; legal text is Reg. (EU) 2026/1740 (workbook `Overview`).

### D2 — Mark-up is applied exactly once, in code

**Evidence that the workbook values exclude the mark-up:**
- Column headers (identical on every country sheet and on `_Other Countries and Territorie`, row 2):
  `Product CN Code / TARIC Code` · `Description` · `Default Value (direct emissions) (tCO2eq/tonne of good)` · `Default Value (indirect emissions) (tCO2eq/tonne of good)` · `Default Value (total emissions) (tCO2eq/tonne of good)` · `Underlying production route determining CBAM BM`.
  There are 6 columns and no per-year columns.
- A search of every cell in all 125 sheets for "mark-up", "markup", "2027" or "2028" returned **nothing**.
- Guidance 3 p114: *"Default values for 2026, 2027 and 2028 onwards shall be increased by a percentage mark-up"*. The Annex values are the base, and the mark-up is added on top.
- Guidance 3 p115: mark-up **10 % in 2026, 20 % in 2027, 30 % from 2028 onwards**; fertilisers 1 % from 2026.

**Implementation:** `default_with_markup(y) = DV_total × (1 + markup(y))`, with `markup` from `config/cbam_rules.yaml`. The function is the only place the mark-up is applied, and a test asserts it is not applied twice.

### D3 — CBAM benchmark selection (by definition, not by closeness to BCG)

**Workbook** `cbam/cbam_benchmarks.xlsx` (Reg. (EU) 2025/2620; version 1, 2025-02-06), sheet `Benchmarks`, header row 1:
`CN code` · `CN Description` · `Column A\nBMg [tCO2e/t]` · `Column A\nProduction route indicator` · `Column B\nBMg [tCO2e/t]` · `Column B\nProduction route indicator`.
No footnotes in the sheet; section-title rows only (r2 Cement, r12 Hydrogen, r14 Fertilisers, r43 Iron & Steel, r1694 Aluminium). Where a CN code has several values, the code is on the first row and the next rows continue it with an empty CN cell:

| Rows | CN | Col A (indicator) | Col B (indicator) |
|---|---|---|---|
| r146–148 | 7208 10 00 (HRC; same pattern for 7208 25 00 … 7208 39 00) | 0.044 (–) | **1.37 (C)** · **0.481 (D)** · **0.072 (E)** |
| r401–403 | 7214 20 00 (rebar) | 0.038 (–) | 1.364 (C) · 0.475 (D) · 0.066 (E) |
| r368–370 | 7213 10 00 | 0.038 (–) | 1.364 (C) · 0.475 (D) · 0.066 (E) |
| r95–97 | 7207 11 14 (semi-finished) | 0.188 (C) · 0.065 (D) · 0.065 (E) | 1.364 (C) · 0.475 (D) · 0.066 (E) |
| r86–88 | 7206 10 00 (ingots) | 0.15 (C) · 0.027 (D) · 0.027 (E) | 1.288 (C) · 0.424 (D) · 0.027 (E) |
| r70 | 7203 10 00 (DRI) | 0.295 | 0.397 |

**Definitions** (Guidance 4):
- p9, footnotes 7–8: Column A = *single production processes*; Column B = *whole production chains*.
- p11, Eq. (2): `SFA_proc = CBAM_y · CSCF_y · BM*_g`, where BM* is *"point 5, Column A"*. This is used with **actual data**.
- p17, Eq. (6): `SEFA_g = CBAM_y · CSCF_y · BM_g`, where BM_g is *"the default CBAM benchmark set out in Column B … this value includes the embedded free allocation for all precursors"*. This is used **where default values are used**.
- p18: *"Column A contains CBAM benchmarks for individual process steps and is relevant when actual data are used … column B cover the entire production chain … relevant … where default values are used."* For selecting BM_g in the default case: *"if applicable, the production route specified for the country of origin in Annex I to the Default Values Act"*.
- p14, Table 2-2: (C) carbon steel BF/BOF · **(D) carbon steel DRI/EAF** · (E) carbon steel scrap/EAF · (1) production years 2026–27 · (2) 2028–30.

**Decision:**

| Case | Benchmark | HRC 7208 value | Reason |
|---|---|---|---|
| **Default-value case** (importer uses default SEE) | Column B, route indicator **from the default-value row** | **1.37 (C)** | G4 p17–18: Column B is used with default values. The route comes from Annex I, and the "Other countries" row for 7208 carries **(C)**. The plant's real DRI-EAF route does not apply, because no actual data is used in this case. |
| **Actual-data case** (verified installation data) | Column A per process step, summed along the precursor chain (G4 Eq. 2–4, p11–17), with route **(D) DRI/EAF** where Column A is route-dependent | HRC step 0.044, plus precursors: semis 7207 0.065 (D) × mass, DRI 7203 0.295 × mass, pellets 2601 12 00 (if a precursor) | G4 p11 and p18. The chain is calculated in `engine/cbam.py` from process-model precursor masses (Phase 3). |
| Cross-check only | Column B **(D)** = 0.481 | — | Whole-chain DRI/EAF value. Shown as a sanity check against the Column A chain sum, never used in place of it. |

BCG figures play no role in this choice. Status: definitions **Verified** (G4 p9, p11, p14, p17–19). The precursor chain for the actual case is **Review** until Guidance 5D is available (steel precursor scope).

### D4 — Grid emission factors

| ID | Value (kg CO₂/kWh) | Definition | Source | Use |
|---|---|---|---|---|
| `EG_GRID_IFI_OM` | 0.5538 | IFI Operating Margin, labelled "including for use in PCAF GHG accounting" | `egypt/ifi_grid_factors_v3_2.xlsx.xlsx`, sheet `Dataset `, row Egypt, col F | **Scope 2 (interim)**, `Review` |
| `EG_GRID_IFI_CM` | 0.4059 | IFI Combined Margin, "Electricity Consumption" column | same, col E | sensitivity low end |
| `EG_GRID_EPD_GABI` | 0.706 | Background electricity used in the Ezz EPDs (GaBi, per BRE PCR PN514 3.1) | `ezz/EZZ STEEL SUEZ CARES EPD 0039 - HRC.pdf` p6 | sensitivity high end; PCF consistency check |
| `EG_GRID_CBAM_ANNEXII` | TO_VERIFY | Country default grid factor, Annex II to Reg. (EU) 2025/2621 | `cbam/reg_2025_2621_default_values.pdf` — **not yet in data/raw** | CBAM indirect emissions (shown for information; iron & steel obligation is direct-only per DV workbook `N/A`) |

The DV workbook `Overview` states that it *"does not contain the default values for indirect emissions and for electricity as a CBAM good contained in Annexes II and III to … Regulation (EU) 2025/2621"*, which is why Annex II must come from the regulation PDF.
What-if: grid factor slider spans **0.406–0.706 kg CO₂/kWh**.

### D5 — Default-value cost check (mark-up applied once)

```
Inputs (HRC, CN 7208, import year 2026)
  DV_total                 = 4.049  t CO2e/t     (Other countries r101; D1)
  mark-up 2026             = 10 %                (G3 p115; D2)
  SEE_default              = 4.049 × 1.10 = 4.4539 t CO2e/t
  BM_g (Column B, (C))     = 1.370  t CO2e/t     (Benchmarks r146; D3)
  CBAM factor 2026         = 0.975               (G4 p13 Table 2-1)
  CSCF 2026                = 1.0 (preliminary)   (G4 p13 Table 2-1)
  SEFA = 0.975 × 1.0 × 1.370 = 1.3358 t CO2e/t
  Net certificates per t   = 4.4539 − 1.3358 = 3.1182 t CO2e/t

Price (project brief, unverified)          € per t HRC
  Q1 2026  €75.36                           €234.98
  Q2 2026  €75.28                           €234.73
  Q3 2026  €82.32                           €256.69
  Q1–Q3 mean €77.65                         €242.13

BCG reference (project brief, unverified):  ≈ €228 /t
```

The gap of about 3 % at the Q1/Q2 price is within what the unknown BCG price assumption could explain. Nothing was tuned. The full actual-vs-default comparison follows in Phase 3.

---

## Phase 3–6 decision record (2026-12-08)

Every decision below is the safest available choice. Each one is labelled in config and the UI and listed in README → TO_VERIFY.

### M1 — Reference plant process model (Calculated from Literature)
Per t finished product: DRI = Suer site pellets 1.5 ÷ Krekel 1.5 t pellets/t DRI = **1.0 t**; crude steel = 1.0 ÷ (0.95 × 1.03) = **1.022 t**; liquid steel 1.053 t.
Stage energy: DRI 10 GJ NG + 120 kWh; EAF 570 kWh/t LS = 600 kWh/t product; casting 0.019 GJ + 10.2 kWh. **Hot rolling = Suer site totals − other stages** = 2.98 GJ NG + 19.8 kWh (Calculated residual, Review: no rolling source, and it includes other site uses). Site energy 15.7 GJ/t.
EAF electrodes are excluded because there is no consumption source (TO_VERIFY). The DRI-share what-if interpolates linearly between Krekel S1 (80 % DRI) and S3 (0 % DRI).

### M2 — Calibration to Ezz public data
- Upstream Scope 3 (purchased materials) = EPD A1-A3 − EPD A2 − on-site (Scope 1 + Scope 2 at the **EPD grid factor 0.706**, so the boundaries match): **HRC 0.806, Rebar 0.517 t CO₂e/t**. Transport = EPD A2.
- Check: the modelled PCF at the EPD grid factor equals the EPD A1-A3 for both products (error 0.00 %, tolerance 2 %). With the plant's own Scope 2 factor (IFI OM 0.554) the PCF is HRC 2,169 / Rebar 1,819 kg/t. The gap to the EPD comes from the grid factor alone.
- **Implied production** = Ezz 2024 energy 8,628,077 GJ ÷ 15.7 GJ/t = **549,559 t/yr** (Calculated, Review). Ezz does not publish tonnage. A sourced figure can be passed as `production_override_t`.
- Product mix (HRC 75 % / Rebar 25 %) and EU export shares (40 % / 15 %) are **Simulated** (config/reference_plant.yaml).
- On-site emissions are mass-allocated between products, because stage data are plant-level.

### M3 — Monthly simulation (Simulated)
Fixed seed 42. Production follows a ±4 % seasonal cosine with 2 % noise, and intensities have 1.5 % noise; summer electricity uplift ×1.03 (Jun–Aug).
Energy is then rescaled so the annual total equals the Ezz 2024 energy exactly (scale 0.986). Two **labelled injected anomalies**:
`ANOM_EAF_ELEC_JUL` (EAF electricity ×1.35 while production ×1.05) and `ANOM_DRI_GAS_OCT` (DRI gas ×1.18 at flat production).
Every row has `data_type = Simulated` and a SIMULATED evidence-file name. The simulated workbook goes through the normal upload pipeline.

### M4 — CBAM actual case and the pellet precursor
- SEE_actual = on-site direct emissions per t (Scope 1, mass-allocated) + pellets per t × pellet SEE.
- **Pellets (CN 2601 12 00) are a CBAM precursor.** The supplier country and data are not in data/raw, so the pellet SEE = "Other countries" default 0.686 × 1.10 mark-up = 0.755 t/t (Review). The Annex IV default (1.61, origin unknown) is shown as a sensitivity.
- SEFA_actual = 0.975 × 1.0 × [A(HRC) 0.044 + 1.022 × (A(slab, route D) 0.065 + 0.978 × (A(DRI) 0.295 + 1.5 × BM(pellets) 0.086))] = **0.522**. Slab CN 7207 12 10, billet 7207 11 14 (`cbam_rules.yaml precursor_chain`, Review until Guidance 5D). Cross-check: Column B route D for HRC = 0.481.
- Cost decomposition shown in the UI: **emissions effect** = (SEE_def − SEE_act) × price and **benchmark effect** = −(SEFA_def − SEFA_act) × price. The benchmark effect is negative: defaults are paired with route (C) 1.37, actual data with the DRI-EAF chain.

### M5 — BCG validation result (not tuned)
| HRC, 2026 Q1 €75.36 | CarbonLens | BCG (project brief, unverified) |
|---|---|---|
| Default values | **€234.98/t** | €228/t |
| Verified actual data | **€103.22/t** | €24/t |

The default case matches within 3 %. The actual case is higher because the pellet precursor adds 1.507 t × 0.755 = **1.137 t CO₂e/t** at default value.
Without the precursor term the actual cost would be (0.754 − 0.522) × 75.36 = **€17.5/t**, close to BCG's €24. This suggests BCG assumed low-emission or verified pellet data, or a different precursor treatment.
Inputs were **not** changed to match. The UI explains the gap, and supplier-verified pellet data is the lever (TO_VERIFY).

### M6 — Hotspots and the "highest month"
"Highest month" = highest **on-site (Scope 1 + 2)** emissions. Scope 3 here is t product × EPD-derived factor, so it only mirrors production (the highest month on all scopes, March, is purely production-driven).
Decomposition vs the average month: production effect = annual intensity × ΔP; intensity effect = Σ stage/source excess over the annual intensity.

### M7 — Anomaly detection and its validation on real data
The methods are transparent: a rule (energy growth − production growth > 20 pp), robust z of intensity (median/MAD) > 3, and IsolationForest (200 trees, seed 42) as a second opinion. On the reference plant both injected anomalies are found, with no other flags.
**UCI validation (real data):** operating weekdays, log(kWh ÷ 21-day centred median), robust z > 3, with 8 spikes × 10 seeds per size. Precision is 1.0 at every size. Recall: 0 % at ×1.2, 1 % at ×1.4, 41 % at ×2, 98 % at ×3.
Raw daily energy has noise σ = 0.226, so the minimum detectable shift is about +97 %. This is why CarbonLens detects on **energy intensity** (energy ÷ production), where the noise is far lower.
The first attempt (daily kWh ÷ weekday median) had poor precision. It was replaced by this detection-power test rather than tuned until it passed.

### M8 — Benchmark harmonisation
The plant is put on the worldsteel boundary: (on-site emissions excluding hot rolling + upstream materials) ÷ crude steel per t product. This removes rolling and A2 transport.
Result: HRC chain 1.77, Rebar chain 1.48 vs worldsteel DRI-EAF 1.66 t CO₂e/t crude steel. Upstream residuals differ by product (EPD-derived), so the two chains differ.
The plant uses its own Scope 2 factor; worldsteel's electricity factors are not documented in data/raw (Review). A direct PCF vs worldsteel comparison is blocked by the boundary guard.

### M9 — What-if and options
- PCF and CBAM are returned separately. Electricity levers (grid factor, renewables, EAF efficiency) change the PCF but **not** the iron & steel CBAM cost (direct only; indirect for information, Review).
- Renewable share = a market-based approximation (grid kWh × (1 − share)).
- DRI-share change: the Scope 3 pellet change is approximated with the pellet default value (Estimated).
- Physical options' CBAM savings assume verified actual data are reported. Under default values a physical reduction saves nothing. `OPT_VERIFIED_DATA` is measured against default values.
- Prioritisation score = 0.4 × reduction + 0.4 × savings + 0.2 × ease (min-max normalised). Difficulty ratings are team judgement.
- **MACC:** no option has a sourced capex or lifetime, so all are excluded ("TO_VERIFY – no cost source") and the MACC is empty by design. A cost typed in the UI is labelled "User input". Discount rate 8 % is a design assumption (Estimated).
- Energy prices: electricity 1.89 EGP/kWh base (2.00 alt, 2.74 upper), gas $8.50/MMBtu base ($12.75 scenario), EUR/EGP 59.64, USD/EGP 52.0 (TO_VERIFY). These are project decisions, not in data/raw.

### M10 — Readiness score
Five groups with 0.2 weight each. Complete = 1, Partial = 0.5, Missing = 0. Items follow the EU communication-template summary. The reference plant's statuses are Simulated, giving 62 %.
It is labelled as data/evidence readiness and is never a compliance verdict.

### M11 — LLM use
Claude (`claude-sonnet-5-5`, effort low) only words chat answers, recommendation cards and report summaries. The agent first builds a deterministic answer from the results. The model receives only the compact JSON of results plus those facts, and must cite numbers and data types.
Without a working key, or on any API error, the app uses the template text and shows "AI offline – template mode". The key is read from `.env` (git-ignored) and never logged.

### M12 — Pellets are a relevant precursor (Guidance 5D, Verified)
Guidance 5D p10 (Table 2-1 fn 4) puts all iron-ore pellet production under "sintered ore" 2601 12 00, and p24 lists sintered ore as a DRI precursor. Purchased pellets are therefore inside the iron & steel CBAM boundary. Purchased precursors take the TOTAL default (p46), and sintered ore is not a CBAM Annex II good, so its indirect emissions count (p9). The pellet DV 0.686 (Other countries, total) × 1.10 = 0.755 was already the right value. `precursor_chain.verification_status` is now Verified; the semis CN codes stay Review.

### M13 — Reg. (EU) 2025/2621 cross-checks
The workbook default values for 2601 12 00, 7208 and 7214 20 00 and Annex IV pellets match the Regulation text (`cbam_regulation_checks.csv`, 9 rows). The Regulation prints mark-up values truncated, not rounded (3.996 × 1.10 = 4.3956 → "4.395"). The check uses a tolerance of 0.001 for mark-up rows only, and the engine keeps the unrounded product (≈ €0.05/t difference). The Annex II Egypt grid factor 0.387 replaces the placeholder for the information-only indirect figure. Scope 2 keeps IFI OM (Review), because the CBAM factor is for CBAM purposes only.

### M14 — Pellet supplier data is the biggest remaining CBAM lever
`pellet_lever.cost_floor_zero_pellets = max(0, on-site direct − SEFA_actual) × price` is the lower bound if pellet emissions were zero. It is €17.54/t for HRC vs €103.22/t with default pellets. A supplier-reported pellet SEE (user input, not marked up) can be entered on the CBAM page. The insight links to readiness item G5.2 "Supplier emissions data".

### M15 — LBNL MACC
Five LBNL-4779E measures are mapped onto plant levers.
- **EAF transformer:** 11 kWh/t LS.
- **Ladle and tundish recuperators:** 28 % / 26 % of casting gas, split by the LBNL case ratio.
- **Reheat recuperator:** 9 % of hot-rolling gas.
- **NG expansion turbine:** 11 GWh/yr self-generation.

Capex rules:
- Capex = case-study USD × 1.50 inflation (Estimated, TO_VERIFY) × EUR per USD (USD/EGP ÷ EUR/EGP) × location factor 1.0 (TO_VERIFY).
- Case-study capex is transferred unscaled (Review).
- Reheat capex = 0.5 yr payback × saved GJ at this plant × US gas price implied by the ladle case ($4.17/GJ).
- Lifetime 15 yr (assumption; not in the guide).

The MACC uses energy savings only (8 % discount rate). CBAM savings can be added with a toggle, but they depend on Simulated volumes. Generic `OPT_*` options keep no cost source and stay excluded.

### M16 — Implied production is a calibration artefact
Implied production = Ezz total energy ÷ modelled GJ/t. It conflicts with public capacity data (Sokhna-Suez EAF ≈ 1.6 Mt/yr; that figure came from the project lead, is not in `data/raw`, and is unverified). So annual CBAM totals (e.g. the earlier "≈ €24.3 M/yr") are **not** shown as headlines. CBAM is reported per tonne and per 10,000 t shipment. The implied production appears only in Reports & Audit → Methodology and in the audit record `CAL_IMPLIED_PRODUCTION`.
