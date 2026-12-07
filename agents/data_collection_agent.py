"""Data Collection Agent: from uploaded documents to approved engine input.

Decision cycle
--------------
Each step runs ``decide -> act -> observe``:

* ``decide()`` is the policy. It looks only at :class:`AgentState` (unread
  files, field statuses, stale checks, open questions, approval) and picks
  the next tool, with a written reason ("thought"). The order is not fixed:
  new documents, a memory hit, a failed plausibility check, an engine issue
  or a person's answer each send the agent back to the step that state needs.
* ``act()`` calls exactly one tool (document reading, extraction and
  normalisation, memory recall, reconciliation, plausibility screening, engine
  validation, asking the person, requesting approval, finalising).
* The tool returns an *observation*, recorded in ``state.trace``.

Stopping conditions
-------------------
* ``awaiting_user``: questions are open; resume with :meth:`answer` then :meth:`run`.
* ``completed``: a person approved every value; the approved payload was saved
  to memory and (when the engine is merged) passed to ``engine.pipeline.run``.
* ``stopped_max_steps``: safety stop.
* ``failed``: an unexpected error in a tool (recorded in the trace).

Principles: never invent a value; every value keeps its source; anything
uncertain goes to a person; nothing reaches the engine without approval.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable

from agents import engine_bridge
from agents.engine_bridge import EngineUnavailable
from agents.memory import AgentMemory
from agents.state import AgentState, FieldState, FileStatus, Question, Step, now
from ingestion.models import SourceRef, TableBlock
from ingestion.normalize import (
    FIELD_ALIASES, Candidate, convert, extract_candidates, find_unit, make_candidate, match_field,
)
from ingestion.readers import ReadLimits, read_file


ROOT = Path(__file__).resolve().parents[1]
PLAUSIBILITY_PATH = ROOT / "config" / "plausibility.json"

# field -> role. "required": engine cannot run without it (engine/validation.py
# _REQUIRED_FIELDS plus CalculationInput.cn_code). "ask": ask once if missing,
# skippable. "context": used if found, never asked for.
FIELD_PLAN: dict[str, str] = {
    "cn_code": "required",
    "production": "required",
    "natural_gas": "required",
    "electricity": "ask",
    "year": "ask",
    "shipment_tonnes": "ask",
    "fuel_oil": "context",
    "coal": "context",
    "plant_name": "context",
    "country": "context",
}

FIELD_LABELS = {
    "cn_code": "CN code of the exported product",
    "production": "annual production (tonnes)",
    "natural_gas": "annual natural gas consumption (m3)",
    "electricity": "annual electricity consumption (MWh)",
    "year": "reporting year",
    "shipment_tonnes": "tonnes shipped to the EU",
    "fuel_oil": "fuel oil consumption",
    "coal": "coal / coke consumption",
    "plant_name": "plant name",
    "country": "country",
}

_REL_TOLERANCE = 0.01  # candidates within 1% are treated as the same value


def _same(a: Candidate, b: Candidate) -> bool:
    if isinstance(a.value, (int, float)) and isinstance(b.value, (int, float)):
        if a.unit != b.unit:
            return False
        scale = max(abs(a.value), abs(b.value), 1e-12)
        return abs(a.value - b.value) / scale <= _REL_TOLERANCE
    return str(a.value).strip().lower() == str(b.value).strip().lower()


def _fmt(candidate: Candidate) -> str:
    value = candidate.value
    if isinstance(value, float):
        value = f"{value:,.6g}"
    unit = f" {candidate.unit}" if candidate.unit else ""
    return f"{value}{unit} ({candidate.source.label()})"


class DataCollectionAgent:
    """See the module docstring for the decision cycle."""

    def __init__(
        self,
        state: AgentState,
        memory: AgentMemory | None = None,
        limits: ReadLimits | None = None,
        max_steps: int = 200,
        plausibility_path: Path = PLAUSIBILITY_PATH,
    ) -> None:
        self.state = state
        self.memory = memory or AgentMemory()
        self.limits = limits or ReadLimits()
        self.max_steps = max_steps
        self.plausibility = json.loads(plausibility_path.read_text(encoding="utf-8"))
        self.tools: dict[str, Callable[..., str]] = {
            "read_document": self.tool_read_document,
            "reconcile_fields": self.tool_reconcile_fields,
            "recall_memory": self.tool_recall_memory,
            "check_plausibility": self.tool_check_plausibility,
            "validate_with_engine": self.tool_validate_with_engine,
            "ask_user": self.tool_ask_user,
            "request_approval": self.tool_request_approval,
            "finalize": self.tool_finalize,
        }
        for name, role in FIELD_PLAN.items():
            if name not in state.fields:
                required = role == "required" or (name == "electricity" and state.include_indirect)
                state.fields[name] = FieldState(field=name, required=required, ask_if_missing=role == "ask")
                if name == "year" and state.period.isdigit() and len(state.period) == 4:
                    # The person stated the reporting period when starting the task.
                    state.fields[name].candidates.append(Candidate(
                        field="year", value=int(state.period), raw_value=state.period,
                        source=SourceRef(file="task setup", kind="unknown", path="reporting period entered by user"),
                        method="user", confidence=1.0,
                    ))

    # ------------------------------------------------------------ construction
    @classmethod
    def start(cls, files: list[str | Path], factory_id: str, period: str,
              include_indirect: bool = False, **kwargs: Any) -> "DataCollectionAgent":
        state = AgentState(
            factory_id=factory_id, period=period, include_indirect=include_indirect,
            files=[FileStatus(path=str(Path(f).resolve()), name=Path(f).name) for f in files],
        )
        return cls(state, **kwargs)

    def add_files(self, files: list[str | Path]) -> None:
        """More documents arrived; the policy will read them on the next run."""
        for f in files:
            self.state.files.append(FileStatus(path=str(Path(f).resolve()), name=Path(f).name))
        self.state.status = "running"

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.state.model_dump_json(indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path, **kwargs: Any) -> "DataCollectionAgent":
        return cls(AgentState.model_validate_json(Path(path).read_text(encoding="utf-8")), **kwargs)

    # ------------------------------------------------------------------ policy
    def decide(self) -> tuple[str, str, dict[str, Any]]:
        """Return (thought, tool name, args) for the current state."""
        s = self.state
        pending = [f for f in s.files if f.status == "pending"]
        if pending:
            return (f"{len(pending)} document(s) not read yet; values cannot be judged before reading them.",
                    "read_document", {"path": pending[0].path})
        if s.dirty:
            return ("Field candidates changed; re-group them to find missing, conflicting and uncertain values.",
                    "reconcile_fields", {})
        unchecked = [f.field for f in s.fields.values()
                     if f.status == "missing" and not f.memory_checked and FIELD_PLAN[f.field] != "context"]
        if unchecked:
            return (f"{', '.join(unchecked)} not found in the documents; check approved values from earlier periods "
                    "(offered as suggestions only).", "recall_memory", {"fields": unchecked})
        if not s.plausibility_checked:
            return ("Values were (re)selected; screen ratios such as MWh/t for unit mistakes.", "check_plausibility", {})
        if s.engine_status == "not_checked":
            return ("Run the engine's own validation so its rules, not a copy of them, decide what is acceptable.",
                    "validate_with_engine", {})
        asked_ids = {q.field for q in s.open_questions}
        to_ask = [f for f in s.unresolved() if f.field not in asked_ids]
        unasked_tables = [t for t in s.ambiguous_tables if not t.get("asked")]
        if to_ask or unasked_tables:
            names = [f.field for f in to_ask] + [f"table {t['file']}" for t in unasked_tables]
            return (f"Cannot resolve {', '.join(names)} from documents alone; a person must decide.",
                    "ask_user", {"fields": [f.field for f in to_ask]})
        if s.open_questions:
            return ("Waiting for answers to open questions.", "wait", {})
        if s.approval is None:
            return ("Every required value has one clear, sourced candidate; ask for approval before use.",
                    "request_approval", {})
        if s.result is None:
            return ("Values approved; save them to memory and hand them to the engine.", "finalize", {})
        return ("Task complete.", "stop", {})

    def run(self) -> AgentState:
        """Run decision steps until a stopping condition is reached."""
        s = self.state
        if s.status in ("completed", "failed"):
            return s
        s.status = "running"
        steps = 0
        while steps < self.max_steps:
            thought, action, args = self.decide()
            if action == "wait":
                s.status = "awaiting_user"
                break
            if action == "stop":
                s.status = "completed"
                break
            step = Step(n=len(s.trace) + 1, thought=thought, action=action, args=args)
            try:
                step.observation = self.tools[action](**args)
            except Exception as error:  # record, stop, never hide
                step.observation = f"ERROR {type(error).__name__}: {error}"
                s.trace.append(step)
                s.status = "failed"
                break
            s.trace.append(step)
            steps += 1
            if s.status in ("awaiting_user", "completed"):
                break
        else:
            s.status = "stopped_max_steps"
        return s

    # ------------------------------------------------------------------- tools
    def tool_read_document(self, path: str) -> str:
        """Read one file (any supported format), extract and normalise candidates."""
        file_status = next(f for f in self.state.files if f.path == path)
        blocks = list(read_file(path, display_name=file_status.name, limits=self.limits))
        issues = [b for b in blocks if b.type == "issue"]
        content = [b for b in blocks if b.type != "issue"]
        file_status.blocks = len(content)
        file_status.kind = (content[0].source.kind if content else (issues[0].source.kind if issues else None))
        file_status.messages = [f"{i.severity}: {i.message} [{i.source.label()}]" for i in issues]
        file_status.status = "read" if content else "failed"

        extraction = extract_candidates(content, aliases=self.memory.aliases(self.state.factory_id))
        added = 0
        for candidate in extraction.candidates:
            if candidate.field in self.state.fields:
                self.state.fields[candidate.field].candidates.append(candidate)
                added += 1
        seen = {(t["file"], t.get("sheet"), t.get("header_row")) for t in self.state.ambiguous_tables}
        for amb in extraction.ambiguous:
            key = (amb.source.file, amb.source.sheet, amb.source.row)
            if key in seen:
                next(t for t in self.state.ambiguous_tables
                     if (t["file"], t.get("sheet"), t.get("header_row")) == key)["fields"].append(amb.field)
                continue
            seen.add(key)
            self.state.ambiguous_tables.append({
                "upload_path": path, "file": amb.source.file, "sheet": amb.source.sheet,
                "header_row": amb.source.row, "page": amb.source.page, "fields": [amb.field],
                "row_count": amb.row_count, "sample": [str(v) for v in amb.sample], "asked": False,
            })
        for route, sources in extraction.process_routes.items():
            self.state.process_routes.setdefault(route, []).extend(s.label() for s in sources[:5])
        self.state.dirty = True
        return (f"{file_status.name}: {file_status.status}, {len(content)} blocks, {len(issues)} read issue(s), "
                f"{added} candidate value(s), {len(extraction.ambiguous)} multi-row column(s), "
                f"process hints: {sorted(extraction.process_routes) or 'none'}.")

    def tool_reconcile_fields(self) -> str:
        """Group candidates per field and set each field's status."""
        summary = []
        for fs in self.state.fields.values():
            if fs.locked or fs.status in ("approved", "skipped"):
                continue
            fs.reasons = []
            if not fs.candidates:
                fs.status, fs.selected = "missing", None
                fs.reasons.append("Not found in any uploaded document.")
                continue
            groups: list[list[Candidate]] = []
            for candidate in fs.candidates:
                for group in groups:
                    if _same(group[0], candidate):
                        group.append(candidate)
                        break
                else:
                    groups.append([candidate])
            if len(groups) > 1:
                fs.status = "conflict"
                fs.selected = None
                fs.reasons.append(f"{len(groups)} different values found: "
                                  + "; ".join(_fmt(max(g, key=lambda c: c.confidence)) for g in groups[:6]))
            else:
                group = groups[0]
                best = max(group, key=lambda c: c.confidence)
                fs.selected = best
                sources = {c.source.file for c in group}
                uncertain = [c for c in group if c.needs_confirmation]
                if uncertain:
                    fs.status = "needs_confirmation"
                    fs.reasons.extend(n for c in uncertain for n in c.notes)
                elif best.method in ("memory", "derived_sum") or (best.confidence < 0.8 and len(sources) < 2):
                    fs.status = "needs_confirmation"
                    fs.reasons.append(f"Low-confidence extraction ({best.method}); "
                                      + ("; ".join(best.notes) if best.notes else "please confirm."))
                else:
                    fs.status = "proposed"
            summary.append(f"{fs.field}={fs.status}")
        self.state.dirty = False
        self.state.plausibility_checked = False
        self.state.engine_status = "not_checked"
        return "Reconciled: " + (", ".join(summary) or "no changes") + "."

    def tool_recall_memory(self, fields: list[str]) -> str:
        found = []
        for name in fields:
            fs = self.state.fields[name]
            fs.memory_checked = True
            history = [h for h in self.memory.recall_approved(self.state.factory_id, name)
                       if h["period"] != self.state.period]
            if not history:
                continue
            latest = history[0]
            fs.candidates.append(Candidate(
                field=name, value=latest["value"], unit=latest["unit"], raw_value=str(latest["value"]),
                source=SourceRef(file=f"memory: approved for {latest['period']}", kind="unknown",
                                 path=latest.get("source")),
                method="memory", confidence=0.4, needs_confirmation=True,
                notes=[f"Value approved for {latest['period']} by {latest['approved_by'] or 'unknown'}; "
                       f"it may not apply to {self.state.period}."],
            ))
            found.append(name)
            self.state.dirty = True
        past = [c for n in fields for c in self.memory.corrections_for(self.state.factory_id, n)]
        note = f" {len(past)} earlier correction(s) on these fields are on record." if past else ""
        return (f"Memory suggestions for: {', '.join(found)}." if found else "No earlier approved values.") + note

    def _num(self, name: str) -> tuple[float, str] | None:
        fs = self.state.fields[name]
        c = fs.selected
        if c is None or not isinstance(c.value, (int, float)) or not math.isfinite(c.value):
            return None
        return float(c.value), (c.unit or "")

    def _production_values(self) -> list[float]:
        """Selected production, or every candidate in tonnes while production is in conflict."""
        selected = self._num("production")
        if selected:
            return [selected[0]] if selected[1] == "t" else []
        return [float(c.value) for c in self.state.fields["production"].candidates
                if c.unit == "t" and isinstance(c.value, (int, float)) and c.value > 0]

    def tool_check_plausibility(self) -> str:
        """Screen ratios for unit mistakes. Ranges are an assumption (see config)."""
        flags = []
        cfg = self.plausibility
        productions = self._production_values()
        checks: list[tuple[str, list[float], dict[str, float], str]] = []
        selected_production = self._num("production")
        if selected_production and selected_production[1] == "t":
            checks.append(("production", [selected_production[0]], cfg["production_t"], "t"))
        if productions:
            electricity = self._num("electricity")
            if electricity and electricity[1] == "MWh":
                checks.append(("electricity", [electricity[0] / p for p in productions],
                               cfg["electricity_mwh_per_t"], "MWh/t"))
            gas = self._num("natural_gas")
            if gas and gas[1] == "m3":
                checks.append(("natural_gas", [gas[0] / p for p in productions], cfg["natural_gas_m3_per_t"], "m3/t"))
        for name, values, bounds, unit in checks:
            fs = self.state.fields[name]
            if fs.locked or fs.status not in ("proposed", "needs_confirmation"):
                continue
            # Flag only if no plausible production value makes the ratio reasonable.
            if all(not bounds["min"] <= v <= bounds["max"] for v in values):
                shown = ", ".join(f"{v:,.4g}" for v in values)
                fs.status = "needs_confirmation"
                fs.reasons.append(
                    f"Suspicious: {shown} {unit} is outside the screening range "
                    f"{bounds['min']}-{bounds['max']} {unit} (often a unit mix-up such as kWh vs MWh). "
                    "The range is a coarse assumption, not a benchmark."
                )
                flags.append(name)
        self.state.plausibility_checked = True
        return f"Plausibility flags: {', '.join(flags)}." if flags else "No plausibility flags."

    def _payload(self, statuses: tuple[str, ...] = ("proposed", "approved", "needs_confirmation")) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        for name, fs in self.state.fields.items():
            c = fs.selected
            if c is None or fs.status not in statuses:
                continue
            if name in engine_bridge_fields():
                payload[name] = {"value": c.value, "unit": c.unit}
            else:
                payload[name] = c.value
        return payload

    def tool_validate_with_engine(self) -> str:
        payload = self._payload()
        if "cn_code" not in payload:
            self.state.engine_status = "issues"
            return "Engine validation deferred: the CN code is still unresolved."
        try:
            issues = engine_bridge.validate(payload)
        except EngineUnavailable as error:
            self.state.engine_status = "unavailable"
            return f"Engine not available yet ({error}); continuing with document checks only."
        except Exception as error:  # e.g. pydantic error building CalculationInput
            issues = [{"field": "input", "status": "suspect", "message": str(error)}]
        self.state.engine_issues = issues
        for issue in issues:
            fs = self.state.fields.get(issue["field"])
            if fs and fs.status in ("proposed", "approved", "needs_confirmation"):
                fs.status, fs.locked = "needs_confirmation", False
                fs.reasons.append(f"Engine validation: {issue['message']}")
        try:
            engine_bridge.cn_row(str(payload["cn_code"]))
        except EngineUnavailable:
            pass
        except Exception as error:
            fs = self.state.fields["cn_code"]
            fs.status, fs.locked = "needs_confirmation", False
            fs.reasons.append(f"CN code not found in the CBAM reference list: {error}")
            issues = issues + [{"field": "cn_code", "status": "suspect", "message": str(error)}]
        self.state.engine_status = "issues" if issues else "ok"
        return f"Engine validation: {len(issues)} issue(s)." + "".join(f" [{i['field']}] {i['message']}" for i in issues)

    def tool_ask_user(self, fields: list[str]) -> str:
        s = self.state
        for name in fields:
            fs = s.fields[name]
            fs.asked = True
            label = FIELD_LABELS[name]
            if fs.status == "missing":
                numeric = FIELD_ALIASES[name][1] in ("mass", "gas", "electricity", "fuel")
                q = Question(kind="provide_value", field=name, allow_skip=not fs.required,
                             prompt=f"Please provide the {label} for {s.period}"
                                    + (", with its unit" if numeric else "")
                                    + ", and the document it comes from.",
                             reason="; ".join(fs.reasons) or "Not found.")
            elif fs.status == "conflict":
                groups: list[Candidate] = []
                for c in sorted(fs.candidates, key=lambda c: -c.confidence):
                    if not any(_same(c, g) for g in groups):
                        groups.append(c)
                q = Question(kind="resolve_conflict", field=name,
                             prompt=f"The documents disagree on the {label}. Which value is correct for {s.period}?",
                             reason="; ".join(fs.reasons),
                             options=[{"choice": i, "value": c.value, "unit": c.unit, "source": c.source.label(),
                                       "method": c.method, "context": c.notes[:1]} for i, c in enumerate(groups)])
            else:
                c = fs.selected
                q = Question(kind="confirm_value", field=name, allow_skip=not fs.required,
                             prompt=f"Please confirm the {label}: {_fmt(c)}" if c else f"Please confirm the {label}.",
                             reason="; ".join(fs.reasons),
                             options=[{"value": c.value, "unit": c.unit, "raw": f"{c.raw_value} {c.raw_unit or ''}".strip(),
                                       "source": c.source.label()}] if c else [])
            s.open_questions.append(q)
        for table in s.ambiguous_tables:
            if table.get("asked"):
                continue
            table["asked"] = True
            where = f"{table['file']}" + (f", sheet {table['sheet']!r}" if table.get("sheet") else "")
            s.open_questions.append(Question(
                kind="select_entity", allow_skip=True,
                prompt=(f"{where} lists {table['row_count']} rows for {', '.join(sorted(set(table['fields'])))}. "
                        "If one row is your factory, give its row number (as shown in the file); otherwise skip."),
                reason="A multi-entity table cannot be attributed to this factory automatically.",
                options=[{"table": s.ambiguous_tables.index(table), "sample": table["sample"]}],
            ))
        s.status = "awaiting_user"
        return f"Asked {len(s.open_questions)} question(s)."

    def tool_request_approval(self) -> str:
        rows = []
        for name, fs in self.state.fields.items():
            if fs.status == "proposed" and fs.selected:
                c = fs.selected
                rows.append({"field": name, "label": FIELD_LABELS[name], "value": c.value, "unit": c.unit,
                             "source": c.source.label(), "method": c.method, "notes": c.notes})
        missing_optional = [n for n, fs in self.state.fields.items() if fs.status in ("missing", "skipped")]
        self.state.open_questions.append(Question(
            kind="approve",
            prompt="Approve these values for the CBAM calculation? Reject any field to correct it.",
            reason=("Not provided: " + ", ".join(missing_optional)) if missing_optional else "All values sourced.",
            options=rows,
        ))
        self.state.status = "awaiting_user"
        return f"Approval requested for {len(rows)} value(s)."

    def tool_finalize(self) -> str:
        s = self.state
        payload = self._payload(("approved",))
        for name, fs in s.fields.items():
            if fs.status == "approved" and fs.selected:
                self.memory.save_approved(s.factory_id, s.period, name, fs.selected.value, fs.selected.unit,
                                          fs.selected.source.label(), s.approval.get("by") if s.approval else None)
        result: dict[str, Any] = {"approved_input": payload, "process_routes": s.process_routes}
        try:
            result["calculation"] = engine_bridge.run(payload, s.include_indirect)
        except EngineUnavailable as error:
            result["calculation"] = None
            result["calculation_pending"] = str(error)
        s.result = result
        s.status = "completed"
        return ("Saved approved values to memory; "
                + ("calculation done." if result.get("calculation") else "calculation pending (engine not merged)."))

    # -------------------------------------------------------- human-in-the-loop
    def _user_candidate(self, name: str, value: Any, unit: str | None, note: str | None) -> Candidate:
        family = FIELD_ALIASES[name][1]
        if family in ("mass", "gas", "electricity", "fuel"):
            number = float(value)
            normalised, norm_unit, notes, _ = convert(name, number, (unit or "").lower() or None)
        else:
            normalised, norm_unit, notes = (int(value) if family == "year" else str(value).strip()), None, []
        return Candidate(
            field=name, value=normalised, unit=norm_unit, raw_value=str(value), raw_unit=unit,
            source=SourceRef(file="user input", kind="unknown", path=note), method="user", confidence=1.0,
            notes=notes,
        )

    def answer(self, question_id: str, response: dict[str, Any], by: str | None = None) -> None:
        """Record a person's answer. Call :meth:`run` afterwards to continue.

        Responses by question kind:
          provide_value   {"value", "unit", "source"?, "label"?} or {"skip": True}
          resolve_conflict {"choice": i} or {"value", "unit"}
          confirm_value   {"confirm": True} or {"value", "unit"} or {"skip": True}
          select_entity   {"row": n} or {"skip": True}
          approve         {"approve": True} or {"approve": False, "reject": [fields], "comment"?}
        """
        s = self.state
        question = next((q for q in s.open_questions if q.id == question_id), None)
        if question is None:
            raise KeyError(f"No open question {question_id!r}.")
        fs = s.fields.get(question.field) if question.field else None

        if question.kind == "approve":
            if response.get("approve"):
                for f in s.fields.values():
                    if f.status == "proposed":
                        f.status = "approved"
                s.approval = {"by": by, "at": now()}
            else:
                for name in response.get("reject", []):
                    rejected = s.fields[name]
                    rejected.status, rejected.locked, rejected.asked = "needs_confirmation", False, False
                    rejected.reasons = [f"Rejected by reviewer: {response.get('comment', 'no comment')}"]
                    # Re-ask without re-running reconciliation (which would reset the rejection).
                s.plausibility_checked = True
        elif question.kind == "select_entity":
            if not response.get("skip"):
                self._select_entity_row(question.options[0]["table"], int(response["row"]))
                s.dirty = True
        elif fs is not None:
            if response.get("skip"):
                if fs.required:
                    raise ValueError(f"{fs.field} is required and cannot be skipped.")
                fs.status, fs.locked = "skipped", True
            elif question.kind == "resolve_conflict" and "choice" in response:
                chosen = next(o for o in question.options if o["choice"] == response["choice"])
                fs.selected = next(c for c in fs.candidates if c.value == chosen["value"] and c.unit == chosen["unit"])
                fs.status, fs.locked = "proposed", True
            elif question.kind == "confirm_value" and response.get("confirm"):
                fs.status, fs.locked = "proposed", True
            elif "value" in response:
                candidate = self._user_candidate(fs.field, response["value"], response.get("unit"), response.get("source"))
                if fs.selected is not None and not _same(fs.selected, candidate):
                    self.memory.save_correction(s.factory_id, fs.field, fs.selected.value, candidate.value,
                                                fs.selected.source.label(), question.reason)
                if response.get("label"):
                    self.memory.save_alias(s.factory_id, response["label"], fs.field)
                fs.candidates.append(candidate)
                fs.selected = candidate
                fs.status = "needs_confirmation" if candidate.notes else "proposed"
                fs.reasons = list(candidate.notes)
                fs.locked = not candidate.notes
            else:
                raise ValueError(f"Unsupported response for {question.kind}: {response}")
            s.plausibility_checked = False
            s.engine_status = "not_checked"

        s.open_questions = [q for q in s.open_questions if q.id != question_id]
        s.answered.append({"question": question.model_dump(), "response": response, "by": by, "at": now()})
        s.status = "running"

    def _select_entity_row(self, table_index: int, row_number: int) -> None:
        table = self.state.ambiguous_tables[table_index]
        aliases = self.memory.aliases(self.state.factory_id)
        for block in read_file(table["upload_path"], display_name=Path(table["upload_path"]).name, limits=self.limits):
            if not (isinstance(block, TableBlock) and block.source.file == table["file"]
                    and block.source.sheet == table.get("sheet") and block.source.row == table.get("header_row")):
                continue
            offset = row_number - block.first_data_row
            if not 0 <= offset < len(block.rows):
                raise ValueError(f"Row {row_number} is outside the table (rows {block.first_data_row}-"
                                 f"{block.first_data_row + len(block.rows) - 1}).")
            row = block.rows[offset]
            for col, title in enumerate(block.header):
                field = match_field(title, aliases)
                if field in self.state.fields and col < len(row) and row[col] is not None:
                    source = block.source.model_copy(update={"row": row_number, "column": title, "method": "table"})
                    candidate = make_candidate(field, row[col], find_unit(title), title, source, "table_column", 0.85)
                    if candidate:
                        candidate.notes.append("Row chosen by a person from a multi-entity table.")
                        self.state.fields[field].candidates.append(candidate)
            return
        raise ValueError("The table could not be found again in the uploaded file.")

    # ---------------------------------------------------------------- reporting
    def summary(self) -> dict[str, Any]:
        s = self.state
        return {
            "task_id": s.task_id, "status": s.status, "factory_id": s.factory_id, "period": s.period,
            "files": [f.model_dump() for f in s.files],
            "fields": {
                n: {"status": f.status, "required": f.required,
                    "value": f.selected.value if f.selected else None,
                    "unit": f.selected.unit if f.selected else None,
                    "source": f.selected.source.label() if f.selected else None,
                    "reasons": f.reasons, "candidates": len(f.candidates)}
                for n, f in s.fields.items()
            },
            "questions": [q.model_dump() for q in s.open_questions],
            "engine_status": s.engine_status,
            "process_routes": s.process_routes,
            "result": s.result,
        }


def engine_bridge_fields() -> tuple[str, ...]:
    return ("production", "natural_gas", "electricity")
