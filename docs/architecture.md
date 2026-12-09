# Architecture

```mermaid
flowchart LR
    subgraph RAW["data/raw (read-only)"]
        EPD[Ezz EPDs + 2024 report]
        CB[CBAM defaults, benchmarks, guidance]
        LIT[Krekel 2026 / Suer 2022]
        WS[worldsteel]
        EG[IFI grid factors, EgyptERA]
        UCI[UCI steel energy series]
    end
    RAW -->|scripts/extract_reference.py| REF[(data/reference/*.csv<br/>value + full metadata)]
    CFG[(config/*.yaml)] --> P
    REF --> P

    subgraph P["carbonlens.pipeline (7 stages)"]
        S1[1 Ingest<br/>loaders] --> S2[2 Validate<br/>clarification questions] --> S3[3 Normalise<br/>units, tags]
        S3 --> S4[4 Calibrate<br/>reference model → EPD] --> S5[5 Calculate<br/>Scope 1/2/3, PCF]
        S5 --> S6[6 CBAM<br/>SEE, SEFA, cost] --> S7[7 Analyse<br/>hotspots, anomalies,<br/>benchmark, readiness,<br/>options]
    end
    UP[Factory upload<br/>template xlsx / csv / manual] --> S1
    RP[scripts/build_reference_plant.py<br/>calibrate + simulate] -->|reference_plant_inputs.xlsx| S1
    S5 & S6 & S7 --> AUD[(Audit trail<br/>formula + inputs + sources)]
    P --> RES[Results]

    subgraph AG["Agents"]
        CO[Coordinator]
        DCA[Data Collection Agent]
        EXA[Explanation Agent<br/>Ask CarbonLens]
        RCA[Recommendations Agent]
        LLM[llm.py<br/>Anthropic, optional]
    end
    RES --> CO --> DCA & EXA & RCA
    EXA -. compact JSON .-> LLM
    RCA -. wording only .-> LLM
    CO --> APP[Streamlit app<br/>Home + 6 pages]
    RES --> REP[reporting: reports, CSV/PDF]
    REP --> APP
```

## Principles

- **One pipeline for every factory.** The demo plant is a normal upload in the standard template, so the reference plant and a real exporter follow the same path.
- **Numbers live in data, not in code.** Reference values are in `data/reference/*.csv` with source, location, data type, boundary and status. Design parameters are in `config/*.yaml`.
- **The audit trail is built while calculating.** Every headline number is an `AuditRecord`: formula text, inputs with reference ids and sources, data type and boundary. The Reports & Audit page lets you drill down through it.
- **Boundary guard.** `normalize/boundary.compare` raises `BoundaryMismatch` across boundaries. worldsteel comparisons only go through `harmonise_to_crude_steel`.
- **The LLM cannot change a number.** Agents build deterministic answers first. The LLM receives only `agents/context.compact_context(results)` plus those facts, and only rewrites the wording. A numeric grounding check rejects any answer containing a number that is not in the prompt. If the call fails or the check rejects the answer, the app falls back to template mode and never crashes. The provider (Anthropic or Groq, OpenAI-compatible) is chosen with `LLM_PROVIDER` in `.env`.

## Package map

| Path | Role |
|---|---|
| `carbonlens/config.py` | yaml + reference-table access (`ref(id)` returns value + metadata) |
| `carbonlens/ingestion/` | template/CSV loader, validation rules |
| `carbonlens/normalize/` | units, boundary guard, data-type tagging, normalisation |
| `carbonlens/reference/` | process model (DRI→EAF→casting→rolling), calibration, monthly simulation |
| `carbonlens/engine/` | emission factors, Scope 1/2/3 calculator, PCF, CBAM |
| `carbonlens/analysis/` | hotspots, anomaly (+ UCI validation), benchmark, readiness |
| `carbonlens/optimization/` | what-if, option evaluation, prioritisation, MACC |
| `carbonlens/agents/` | coordinator, three agents, LLM wrapper, compact context |
| `carbonlens/reporting/` | audit trail, report builder, CSV/PDF export |
| `app/` | `Home.py`, `pages/1-6`, components (theme, badges, KPI cards, charts, layout) |
| `scripts/` | extract_reference, build_templates, build_reference_plant, run_pipeline |
| `tests/` | 54 tests: units, validation, calibration, PCF, CBAM, boundary, anomaly, agents, every page, exports |
