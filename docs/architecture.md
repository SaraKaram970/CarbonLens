# Architecture

CarbonLens starts as a set of separate interface, agent, and calculation modules. This document describes the intended roles; the project is not yet implemented.

- `app/`: the user interface, organized into pages and reusable components.
- `agents/`: AI-assisted data collection, reporting, and explanation workflows (Person B).
- `engine/`: emissions, CBAM cost, validation, benchmarking, and optimization logic (Person A).
- `schemas/`: shared factory and calculation data structures.
- `data/raw/`: location for source data awaiting processing.
- `data/processed/`: location for normalized data used by workflows.
- `data/reference/`: location for verified reference material; no factors are included in this scaffold.
- `data/sample_factory/`: location reserved for explicitly supplied sample-factory files.
- `reports/`: location for generated compliance reports.
- `tests/`: tests for agents, reporting, calculations, and validation.
- `docs/`: project architecture, data dictionary, and workflow documentation.
