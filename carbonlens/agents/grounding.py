"""Numeric grounding guard: every number in an LLM answer must come from the prompt (pipeline JSON / facts).

The LLM may only *word* pipeline numbers. If its text contains a number that is not in the prompt
(allowing for display rounding, % vs fraction, and 'million'/'M' scaling), the answer is rejected and
the caller falls back to its deterministic template. Small integers (counts, months, scopes, ranks)
and years are always allowed.
"""
from __future__ import annotations

import re

from carbonlens.config import cfg

_SEP = r"[ ,   ]"
_NUM = re.compile(rf"(?<![\w.])(\d{{1,3}}(?:{_SEP}\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?)(\s*(?:million|mn|M\b|k\b|%))?", re.IGNORECASE)


def _numbers(text: str) -> list[tuple[float, int, str]]:
    out = []
    for m in _NUM.finditer(text):
        raw, suf = m.group(1), (m.group(2) or "").strip().lower()
        if re.fullmatch(rf"\d{{1,3}}(?:{_SEP}\d{{3}})+(?:\.\d+)?", raw):
            raw = re.sub(_SEP, "", raw)
        dec = len(raw.split(".")[1]) if "." in raw else 0
        out.append((float(raw), dec, suf))
    return out


def _allowed(prompt: str) -> list[float]:
    vals = set()
    for v, _, _ in _numbers(prompt):
        vals.update({v, v * 100, v / 100})
    for m in re.finditer(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", prompt):        # raw JSON numbers (no separators)
        try:
            v = abs(float(m.group()))
        except ValueError:
            continue
        vals.update({v, v * 100, v / 100})
    return sorted(vals)


def ungrounded(answer: str, prompt: str) -> list[str]:
    """Numbers in `answer` that cannot be traced to `prompt` (empty list = grounded)."""
    g = cfg("settings")["llm"]["grounding"]
    allowed = _allowed(prompt)
    bad = []
    for v, dec, suf in _numbers(answer):
        if v <= g["always_allowed_max_int"] and v == int(v) or g["year_min"] <= v <= g["year_max"] and v == int(v):
            continue
        scale = {"million": 1e6, "mn": 1e6, "m": 1e6, "k": 1e3}.get(suf, 1.0)
        x = v * scale
        tol_abs = 10 ** -dec * scale + 1e-9                           # one display unit: rounding or truncation of the shown value
        if not any(abs(x - a) <= max(tol_abs, g["rel_tol"] * a) for a in allowed):
            bad.append(f"{v:g}{suf}")
    return bad
