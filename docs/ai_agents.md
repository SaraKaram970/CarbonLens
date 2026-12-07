# CarbonLens AI components (Person B)

Data Collection Agent, multi-format ingestion, knowledge base, the fine-tuning pipeline
and the Recommendation AI. The calculation engine (Person A, branch `feat/engine-core`) is
used through `agents/engine_bridge.py` and is not re-implemented here.

```
uploads ─► ingestion/ (detect, read, normalise; every value keeps file/page/sheet/row)
             │
             ▼
   agents/data_collection_agent.py ── decide → act → observe ──┐
     tools: read_document · reconcile_fields · recall_memory    │  state: agents/state.py
            check_plausibility · validate_with_engine           │  memory: agents/memory.py (SQLite)
            ask_user · request_approval · finalize              │
             │  (person answers / approves)  ◄──────────────────┘
             ▼
   approved input ─► engine_bridge ─► engine.validation.validate / engine.pipeline.run   (Person A)
             │
             ▼
   agents/recommendations.py
     1 indicators (engine)   2 measure selection: fine-tuned Gemini ▸ fallback: similar ITAC plants
     3 savings: ITAC training statistics × plant consumption, then engine.optimization.evaluate_lever
     4 evidence: knowledge/ (trusted documents) + ITAC statistics   5 why / assumptions / limitations
```

## Data Collection Agent

* **State** (`AgentState`): task, files and read status, per-field candidates with sources,
  field status (`missing`, `conflict`, `needs_confirmation`, `proposed`, `approved`, `skipped`),
  open questions, answers, engine issues, approval, and a step-by-step trace. It serialises to
  JSON, so a session can wait for a person and resume later (`save` / `load`).
* **Policy** (`decide`): chooses the next tool from the state, e.g. new documents → read; changed
  candidates → reconcile; missing values → check memory; values (re)selected → plausibility and
  engine validation; unresolved → ask; all clear → request approval; approved → finalise.
  Answers, rejections and new uploads send it back to whichever step the state needs.
* **Stops** when it waits for a person (`awaiting_user`), finishes (`completed`), hits
  `max_steps`, or a tool fails (`failed`, with the error in the trace).
* **Human in the loop**: conflicts, unit doubts (Nm3, short tons, gas in MMBtu/GJ), derived sums,
  memory suggestions, suspicious ratios, engine issues and multi-plant tables all become
  questions. Nothing reaches the engine before a named person approves.
* **Memory**: approved values (offered as suggestions next period, never applied silently),
  corrections, and label aliases a person taught it.

```python
from agents.data_collection_agent import DataCollectionAgent

agent = DataCollectionAgent.start(["energy.xlsx", "report.pdf"], factory_id="plant-1", period="2026")
agent.run()                                  # -> status "awaiting_user"
for q in agent.state.open_questions:
    print(q.id, q.kind, q.prompt, q.reason, q.options)
agent.answer(q.id, {"value": 14_500_000, "unit": "m3", "source": "gas bills 2026"}, by="energy manager")
agent.run()                                  # continues; eventually asks for approval
```

## Supported formats

PDF (text; scanned pages via OCR when Tesseract is installed), XLSX, XLS, CSV/TSV, DOCX, TXT,
JSON, XML, PNG/JPG/TIFF (OCR), ZIP (nested up to 2 levels, zip-bomb and path-traversal guards).
File type is detected from content, not only the extension. Readers stream page by page or row
by row; unreadable files become `ReadIssue`s instead of stopping the batch.

## Fine-tuning (Vertex AI, Gemini supervised tuning)

Training data comes from the U.S. DOE ITAC database (`data/training/ITAC_Database_*.xlsx`),
which records the measures assessment engineers recommended for each plant. The labels are
those real recommendations: the official ARC description (from `ARC_List_V21.1.pdf`), ranked
by the engineers' estimated cost saving. No label is written by us or by an LLM. The model is
not taught savings numbers or rationales. Numbers are computed deterministically, and the
database contains no rationales.

| step | command |
|---|---|
| build + validate splits | `python -m finetune prepare` |
| re-validate | `python -m finetune validate` |
| preview the job | `python -m finetune submit --dry-run` |
| upload to GCS and start tuning | `python -m finetune submit` |
| poll; activates the model on success | `python -m finetune status --wait` |
| evaluate on the held-out test split | `python -m finetune evaluate --tuned --base` |

Splits (current data): 424 train, 55 validation, 84 test (iron & steel NAICS 3311/3312/33151x,
or SIC 3312-3325 when NAICS is missing). Possible repeat visits to a plant (same state +
products + industry code) are kept in one split. Test = plants whose latest visit is 2018 or
later. The test split is never written in a training format.

Baselines on the test split (k = 5, exact ARC codes / ARC sub-category):

| recommender | P@5 | R@5 | F1@5 | F1@5 sub-category |
|---|---|---|---|---|
| popularity | 0.338 | 0.319 | 0.316 | 0.604 |
| similar plants (k-NN) | 0.381 | 0.350 | 0.354 | 0.588 |

The fine-tuned model is worth using only if it beats these numbers.

Setup: copy `.env.example` to `.env`, set `GOOGLE_CLOUD_PROJECT`, `CARBONLENS_GCS_BUCKET`, run
`gcloud auth application-default login`. The project needs the Vertex AI API enabled and
tuning quota.

## Knowledge base

`python -m knowledge build` indexes the documents listed in `config/knowledge_sources.json`
(TF-IDF, offline). Factory documents are inputs, not evidence, and are not indexed.
`python -m knowledge search "waste heat recovery"`.

**Known gap**: the current trusted documents are sector-level (IEA benchmarking, Nature
decarbonisation pathways). They rarely discuss plant-level measures such as compressed-air
leaks or motor efficiency, so most recommendations currently cite ITAC statistics only.
Adding plant-level technical references would strengthen the evidence, for example the EU
Iron and Steel BREF / BAT conclusions, or U.S. DOE steel energy bandwidth studies and system
tip sheets.

## Assumptions to review

* `config/plausibility.json` ranges are coarse unit-error screens, marked ASSUMPTION.
* ITAC savings come from U.S. small and medium plants; large integrated plants may differ.
* Gas energy content for profiles uses the engine's `natural_gas_ncv` (marked ASSUMPTION in
  Person A's reference data).
* ITAC resource codes EC/E1 (kWh) and E2 (MMBtu) were checked by comparing conserved/usage
  ratios. The ITAC dictionary does not define them.
