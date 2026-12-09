# CarbonLens — 5-minute demo script

**Before you start:** `streamlit run app/Home.py`, wait until the Overview page shows the KPI cards. Use the top navigation.
The reference plant is pre-loaded. Every figure below is from it, with Simulated monthly data.

| Time | Page / click | What to say |
|---|---|---|
| 0:00–0:40 | **Overview** | "An Egyptian DRI-EAF steel exporter faces CBAM from 2026. CarbonLens turns plant data into verifier-ready numbers. This is our reference plant, calibrated to Ezz Steel's public EPDs and energy report. Note the dashed **Simulated** badge: monthly data are simulated, never presented as Ezz data." Point to the KPI row: PCF HRC **2,169** / Rebar **1,819 kg CO₂e/t**, CBAM HRC **€103 vs €235/t** (€1.32 M saved per 10,000 t shipment), readiness **62 %**. Then the amber insight box: "Biggest remaining CBAM lever: supplier data for purchased pellets, €103/t → ~€17.5/t." |
| 0:40–1:20 | **Data** → *Load energy_with_errors.csv* → *Validation report* tab | "Real factory files are messy. A number without a unit is never guessed: CarbonLens asks 'kWh or MWh?'." Show the clarification question, pick an answer, click *Apply answers and re-run*. Then choose **Reset plant** in the top navigation. |
| 1:20–1:50 | **Inventory** | Scope 1/2/3 cards, each with its boundary. "With the EPD's grid factor the model reproduces Ezz's 2,280 kg/t exactly. With the plant's own grid factor it is 2,169. Every factor is in the registry with its source." |
| 1:50–2:50 | **CBAM** then **Diagnosis** | Click a suggested chat question from the floating chat launcher, then show the *Anomalies* and *Benchmark* tabs. |
| 2:50–3:40 | **CBAM** | Read the legal note: "We are not a verifier. The EU importer is liable." Show the default-vs-actual bars, waterfall and pellet insight. Then the readiness gauge and highlighted checklist row **G5.2 Supplier emissions data**. |
| 3:40–4:30 | **Optimize** | Move the grid-factor slider: PCF falls, CBAM unchanged ("steel CBAM counts direct emissions only"). Lower the DRI share: both fall. *Recommendations* tab shows the top three cards; the prioritisation table retains the full list. |
| 4:30–5:00 | **Reports** | Choose a report → **Download PDF**. Open *Audit trail explorer* and *Methodology*. |

**Backup questions for the chat:** "What is our PCF for HRC and is it comparable with the EPD?" · "What should we do first to reduce emissions?" · "What is our CBAM readiness?"

**Chat:** answers are grounded in the same pipeline results; English exports remain unchanged.
