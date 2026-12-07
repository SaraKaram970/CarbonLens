"""Persistent agent memory (SQLite).

Stores three things, each with who/when/where provenance:

* ``approved_values`` - values a person approved for a factory and period;
  offered back as *suggestions* next time (never applied silently).
* ``corrections`` - a value the agent extracted and the value the person
  replaced it with, so repeat mistakes from the same source can be flagged.
* ``label_aliases`` - a source label the person mapped to a field (e.g.
  "Gas cons. Nm3 (plant 2)" -> natural_gas), reused by extraction.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from ingestion.normalize import normalize_label


DEFAULT_PATH = Path(__file__).resolve().parents[1] / "data" / "processed" / "agent_memory.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS approved_values (
    factory_id TEXT NOT NULL, period TEXT NOT NULL, field TEXT NOT NULL,
    value_json TEXT NOT NULL, unit TEXT, source TEXT, approved_by TEXT, approved_at TEXT NOT NULL,
    PRIMARY KEY (factory_id, period, field)
);
CREATE TABLE IF NOT EXISTS corrections (
    id INTEGER PRIMARY KEY AUTOINCREMENT, factory_id TEXT NOT NULL, field TEXT NOT NULL,
    extracted_json TEXT, corrected_json TEXT NOT NULL, source TEXT, reason TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS label_aliases (
    factory_id TEXT NOT NULL, label TEXT NOT NULL, field TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (factory_id, label)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AgentMemory:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_PATH
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(self.path))
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    # approved values -----------------------------------------------------
    def save_approved(self, factory_id: str, period: str, field: str, value: Any,
                      unit: str | None, source: str | None, approved_by: str | None) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO approved_values VALUES (?,?,?,?,?,?,?,?)",
                (factory_id, period, field, json.dumps(value), unit, source, approved_by, _now()),
            )

    def recall_approved(self, factory_id: str, field: str) -> list[dict[str, Any]]:
        """Previously approved values for a field, newest period first."""
        rows = self._db.execute(
            "SELECT period, value_json, unit, source, approved_by, approved_at FROM approved_values "
            "WHERE factory_id=? AND field=? ORDER BY period DESC",
            (factory_id, field),
        ).fetchall()
        return [
            {"period": p, "value": json.loads(v), "unit": u, "source": s, "approved_by": b, "approved_at": a}
            for p, v, u, s, b, a in rows
        ]

    # corrections ---------------------------------------------------------
    def save_correction(self, factory_id: str, field: str, extracted: Any, corrected: Any,
                        source: str | None, reason: str | None) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO corrections (factory_id, field, extracted_json, corrected_json, source, reason, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (factory_id, field, json.dumps(extracted), json.dumps(corrected), source, reason, _now()),
            )

    def corrections_for(self, factory_id: str, field: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT field, extracted_json, corrected_json, source, reason, created_at FROM corrections WHERE factory_id=?"
        params: tuple[Any, ...] = (factory_id,)
        if field:
            query += " AND field=?"
            params += (field,)
        return [
            {"field": f, "extracted": json.loads(e) if e else None, "corrected": json.loads(c),
             "source": s, "reason": r, "created_at": t}
            for f, e, c, s, r, t in self._db.execute(query + " ORDER BY id DESC", params)
        ]

    # label aliases -------------------------------------------------------
    def save_alias(self, factory_id: str, label: str, field: str) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO label_aliases VALUES (?,?,?,?)",
                (factory_id, normalize_label(label), field, _now()),
            )

    def aliases(self, factory_id: str) -> dict[str, str]:
        return dict(self._db.execute(
            "SELECT label, field FROM label_aliases WHERE factory_id=?", (factory_id,)
        ).fetchall())
