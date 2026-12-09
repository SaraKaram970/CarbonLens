"""Recommendations Agent: ranked option cards. Numbers from optimisation; LLM (optional) only words them."""
from __future__ import annotations

import json

from carbonlens.agents import llm
from carbonlens.agents.base import Agent, AgentOutput
from carbonlens.config import cfg

SYSTEM = ("You write short recommendation cards for a steel plant manager. Use ONLY the numbers given; do not add new figures. "
          "Two sentences per card: what to do and why it matters (emissions, CBAM cost, energy cost). Mention 'Estimated' for savings "
          "and 'TO_VERIFY' where cost data are missing. Return a JSON list of strings, one per card, same order.")


def _card_text(o: dict) -> str:
    parts = [f"Reduces about {o['reduction_t']:,.0f} t CO2e/yr" if o["reduction_t"] > 0.5 else "No physical reduction"]
    per_t = {p: -v for p, v in o["cbam_delta_per_t"].items()}
    if per_t and max(per_t.values()) > 0.005:
        ship = cfg("settings")["reporting"]["shipment_t"]
        p0 = "HRC" if "HRC" in per_t else next(iter(per_t))
        parts.append(f"lowers CBAM cost by ≈ €{per_t[p0]:,.2f}/t {p0} (€{per_t[p0] * ship:,.0f} per {ship:,} t shipment; {o['cbam_note']})")
    elif o["option_id"] != "OPT_VERIFIED_DATA":
        parts.append("no CBAM effect (iron & steel CBAM covers direct emissions only)")
    if o.get("capex") is not None:
        parts.append(f"capex ≈ €{o['capex']:,.0f} ({o['cost_status']})")
    if o["energy_saving_eur"] is None:
        parts.append(o["energy_note"])
    elif o["energy_saving_eur"] > 0.5:
        parts.append(f"saves ≈ €{o['energy_saving_eur']:,.0f}/yr energy cost")
    return "; ".join(parts) + f". Cost: {o['cost_status']}. Difficulty: {o['difficulty']} (team judgement)."


class RecommendationsAgent(Agent):
    name = "Recommendations Agent"

    def cards(self, use_ai: bool = False) -> AgentOutput:
        pri = self.res.analysis.get("priorities", [])
        texts = [_card_text(o) for o in pri]
        mode = "template"
        if use_ai and pri:
            payload = [{**{k: o[k] for k in ("name", "reduction_t", "energy_saving_eur", "cost_status", "difficulty", "cbam_note")}, "cbam_saving_eur_per_t": {p: -v for p, v in o["cbam_delta_per_t"].items()}} for o in pri]
            out = llm.complete(SYSTEM, [{"role": "user", "content": json.dumps(payload, default=str)}], max_tokens=1200)
            try:
                lst = json.loads(out[out.index("["): out.rindex("]") + 1]) if out else None
                if isinstance(lst, list) and len(lst) == len(pri):
                    texts, mode = [str(t) for t in lst], "ai"
            except (ValueError, json.JSONDecodeError):
                pass
        cards = [{**o, "text": t} for o, t in zip(pri, texts)]
        return AgentOutput(self.name, f"{len(cards)} options ranked", mode=mode, data={"cards": cards})
