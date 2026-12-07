"""Validate fine-tuning JSONL files before upload.

Limits are from Google's Gemini supervised tuning documentation (read
2026-12-06): JSONL, max 131,072 input+output tokens per example, max 1 GB per
file, validation set max 5,000 examples; Google recommends starting with at
least 100 examples. Token counts here are a conservative estimate
(characters / 3); exact counts need the provider's tokenizer.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from finetune.arc_codes import load_arc_codes
from finetune.formats import parse_output


MAX_TOKENS_PER_EXAMPLE = 131_072
MAX_FILE_BYTES = 1024 ** 3
MAX_VALIDATION_EXAMPLES = 5_000
RECOMMENDED_MIN_TRAIN = 100
HARD_MIN_TRAIN = 10


def _vertex_parts(line: dict[str, Any]) -> tuple[str, str, list[str]]:
    errors: list[str] = []
    contents = line.get("contents")
    if not isinstance(contents, list) or len(contents) < 2:
        return "", "", ["'contents' must be a list with a user turn and a model turn"]
    roles = [c.get("role") for c in contents]
    if roles[-1] != "model":
        errors.append("last turn must have role 'model'")
    if any(r not in ("user", "model") for r in roles):
        errors.append(f"roles must be 'user' or 'model', got {roles}")
    if any(a == b for a, b in zip(roles, roles[1:])):
        errors.append("roles must alternate")
    texts = []
    for c in contents:
        parts = c.get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if not text.strip():
            errors.append("empty turn text")
        texts.append(text)
    system = line.get("systemInstruction", {})
    system_text = "".join(p.get("text", "") for p in system.get("parts", [])) if system else ""
    return system_text + "".join(texts[:-1]), texts[-1], errors


def validate_file(path: Path, kind: str = "train") -> dict[str, Any]:
    arc = load_arc_codes()
    report: dict[str, Any] = {"file": str(path), "kind": kind, "examples": 0, "errors": [], "warnings": []}
    if path.stat().st_size > MAX_FILE_BYTES:
        report["errors"].append("file larger than 1 GB")
    prompts: set[str] = set()
    with path.open(encoding="utf-8") as handle:
        for number, raw in enumerate(handle, start=1):
            if not raw.strip():
                continue
            report["examples"] += 1
            try:
                line = json.loads(raw)
            except json.JSONDecodeError as error:
                report["errors"].append(f"line {number}: invalid JSON ({error})")
                continue
            prompt, answer, errors = _vertex_parts(line)
            report["errors"].extend(f"line {number}: {e}" for e in errors)
            if (len(prompt) + len(answer)) / 3 > MAX_TOKENS_PER_EXAMPLE:
                report["errors"].append(f"line {number}: example may exceed {MAX_TOKENS_PER_EXAMPLE} tokens")
            parsed = parse_output(answer)
            if parsed is None:
                report["errors"].append(f"line {number}: model turn is not valid recommendation JSON")
            else:
                unknown = [r.arc_code for r in parsed.recommendations if r.arc_code not in arc]
                if unknown:
                    report["errors"].append(f"line {number}: unknown ARC code(s) {unknown}")
                if not parsed.recommendations:
                    report["errors"].append(f"line {number}: no recommendations")
            if prompt in prompts:
                report["warnings"].append(f"line {number}: duplicate prompt within file")
            prompts.add(prompt)
    n = report["examples"]
    if kind == "train":
        if n < HARD_MIN_TRAIN:
            report["errors"].append(f"only {n} training examples (minimum {HARD_MIN_TRAIN})")
        elif n < RECOMMENDED_MIN_TRAIN:
            report["warnings"].append(f"{n} training examples; Google recommends starting with at least {RECOMMENDED_MIN_TRAIN}")
    if kind == "validation" and n > MAX_VALIDATION_EXAMPLES:
        report["errors"].append(f"validation set has {n} examples (max {MAX_VALIDATION_EXAMPLES})")
    report["_prompts"] = prompts
    return report


def validate_splits(files: dict[str, Path]) -> dict[str, Any]:
    """Validate each split and check that no prompt appears in two splits (leakage)."""
    reports = {split: validate_file(path, split) for split, path in files.items()}
    leaks = []
    names = list(reports)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            overlap = reports[a]["_prompts"] & reports[b]["_prompts"]
            if overlap:
                leaks.append(f"{len(overlap)} identical prompt(s) shared by {a} and {b}")
    for report in reports.values():
        report.pop("_prompts")
    ok = not leaks and all(not r["errors"] for r in reports.values())
    return {"ok": ok, "leakage": leaks, "splits": reports}
