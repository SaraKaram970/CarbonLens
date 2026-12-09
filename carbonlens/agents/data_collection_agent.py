"""Data Collection Agent (Module 01): turns validation issues into a checklist and clarification questions.

Deterministic — it never guesses a unit or a value; it asks.
"""
from __future__ import annotations

import pandas as pd

from carbonlens.agents.base import Agent, AgentOutput
from carbonlens.normalize.tagging import data_quality_mix


class DataCollectionAgent(Agent):
    name = "Data Collection Agent"

    def issues_table(self) -> pd.DataFrame:
        rows = [i.to_dict() for i in self.res.issues]
        df = pd.DataFrame(rows, columns=["severity", "sheet", "row", "column", "code", "message", "question", "options"])
        order = {"error": 0, "warning": 1, "info": 2}
        return df.sort_values("severity", key=lambda s: s.map(order)).reset_index(drop=True)

    def questions(self) -> list[dict]:
        return [{"sheet": i.sheet, "row": i.row, "question": i.question, "options": i.options or []}
                for i in self.res.issues if i.question]

    def run(self) -> AgentOutput:
        df = self.issues_table()
        fd = self.res.factory
        n_err, n_warn = int((df.severity == "error").sum()), int((df.severity == "warning").sum())
        mix = data_quality_mix(fd.production, fd.energy, fd.materials)
        months = sorted(fd.production.month.unique()) if not fd.production.empty else []
        lines = [f"Loaded '{fd.source_name}': {len(fd.production)} production rows, {len(fd.energy)} energy rows, "
                 f"{len(fd.materials)} material rows covering {len(months)} months"
                 + (f" ({months[0]} to {months[-1]})." if months else "."),
                 f"Validation: {n_err} errors (rows excluded: {fd.excluded_rows}), {n_warn} warnings."]
        q = self.questions()
        if q:
            lines.append(f"{len(q)} question(s) need your answer before these rows can be used — CarbonLens never guesses units.")
        dom = max(mix, key=mix.get)
        lines.append(f"Data quality: {mix[dom]:.0%} of activity rows are '{dom}'.")
        if mix.get("Simulated", 0) > 0:
            lines.append("Simulated rows are for demonstration only and must be replaced by metered or invoiced data before verification.")
        return AgentOutput(self.name, " ".join(lines), data={"issues": df, "questions": q, "mix": mix})
