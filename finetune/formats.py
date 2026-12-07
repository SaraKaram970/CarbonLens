"""Prompt rendering and provider JSONL formats.

``render_profile`` is used for BOTH training data and live inference, so the
fine-tuned model always sees inputs in exactly the form it was trained on.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field, ValidationError


SYSTEM_INSTRUCTION = (
    "You are an industrial energy assessment assistant for iron and steel plants. "
    "Given a plant's energy profile, list the energy-management measures an industrial "
    "assessment engineer would recommend, as IAC Assessment Recommendation Codes (ARC), "
    "ranked by expected annual cost saving. Reply with JSON only: "
    '{"recommendations": [{"arc_code": "2.xxxx", "measure": "...", "category": "...", "resource": "..."}]}. '
    "Use only official ARC codes. Do not estimate savings; they are calculated separately."
)

RESOURCE_VALUES = ("electricity", "electricity_demand", "electricity_fees", "natural_gas", "lpg",
                   "fuel_oil", "coal", "other_gas", "other_energy", "other")


def render_profile(profile: dict[str, Any]) -> str:
    lines = ["Plant energy profile:", f"- Industry: {profile['industry']}", f"- Products: {profile['products']}"]
    if profile.get("employees"):
        lines.append(f"- Employees: {profile['employees']:.0f}")
    if profile.get("operating_hours_per_year"):
        lines.append(f"- Operating hours per year: {profile['operating_hours_per_year']:.0f}")
    energy = profile.get("energy", {})
    total = sum(e["gj"] for e in energy.values() if e.get("gj"))
    lines.append("- Annual energy use:")
    for carrier, e in sorted(energy.items(), key=lambda kv: -(kv[1].get("gj") or 0)):
        share = f", {100 * e['gj'] / total:.0f}% of site energy" if total and e.get("gj") else ""
        amount = f"{e['amount']:,.0f} {e['unit']} = " if e.get("amount") is not None else ""
        gj = f"{e['gj']:,.0f} GJ" if e.get("gj") is not None else "amount not stated"
        lines.append(f"  - {carrier.replace('_', ' ')}: {amount}{gj}{share}")
    if profile.get("electricity_demand_kw_month"):
        lines.append(f"- Electricity demand: {profile['electricity_demand_kw_month']:,.0f} kW-months per year")
    if profile.get("process_routes"):
        lines.append(f"- Documented process routes: {', '.join(profile['process_routes'])}")
    return "\n".join(lines)


class Recommendation(BaseModel):
    arc_code: str = Field(pattern=r"^2\.\d{4}$")
    measure: str
    category: str = ""
    resource: str = "other"


class ModelOutput(BaseModel):
    recommendations: list[Recommendation]


def target_text(target: list[dict[str, Any]]) -> str:
    return json.dumps({"recommendations": target}, ensure_ascii=False)


def parse_output(text: str) -> ModelOutput | None:
    """Parse a model reply; tolerate a ```json fence, reject anything else."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned[4:] if cleaned.lower().startswith("json") else cleaned
    try:
        return ModelOutput.model_validate_json(cleaned.strip())
    except ValidationError:
        return None


def to_vertex(profile: dict[str, Any], target: list[dict[str, Any]]) -> dict[str, Any]:
    """Gemini supervised tuning line (Vertex AI JSONL)."""
    return {
        "systemInstruction": {"role": "system", "parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": [
            {"role": "user", "parts": [{"text": render_profile(profile)}]},
            {"role": "model", "parts": [{"text": target_text(target)}]},
        ],
    }


def to_openai_chat(profile: dict[str, Any], target: list[dict[str, Any]]) -> dict[str, Any]:
    """Chat-completions JSONL, kept for portability to other providers."""
    return {"messages": [
        {"role": "system", "content": SYSTEM_INSTRUCTION},
        {"role": "user", "content": render_profile(profile)},
        {"role": "assistant", "content": target_text(target)},
    ]}


FORMATS = {"vertex": to_vertex, "openai_chat": to_openai_chat}
