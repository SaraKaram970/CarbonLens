"""Evaluate recommenders on the held-out TEST split.

Metrics compare a recommender's top-k ARC codes with the measures the
assessment engineers actually recommended for that plant:

* precision@k, recall@k, F1@k on exact ARC codes;
* the same at ARC sub-category level (e.g. 2.24 Heat recovery), which credits
  the right kind of measure even when the exact variant differs;
* valid-JSON rate (LLM recommenders only).

Baselines (popularity, similar plants) need no API. The tuned model, and the
same base model without tuning, are evaluated through the provider when
configured, so the comparison shows what fine-tuning added.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Callable

from finetune.baselines import PopularityRecommender, SimilarPlantRecommender
from finetune.formats import SYSTEM_INSTRUCTION, parse_output, render_profile
from finetune.prepare import load_examples


ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "reports" / "evaluation"


def _prf(predicted: list[str], actual: list[str]) -> tuple[float, float, float]:
    p_set, a_set = set(predicted), set(actual)
    hit = len(p_set & a_set)
    precision = hit / len(p_set) if p_set else 0.0
    recall = hit / len(a_set) if a_set else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def score(predict: Callable[[dict[str, Any]], list[str] | None], k: int = 5,
          split: str = "test", limit: int | None = None) -> dict[str, Any]:
    examples = load_examples(split)[:limit]
    totals = {"p": 0.0, "r": 0.0, "f1": 0.0, "p_sub": 0.0, "r_sub": 0.0, "f1_sub": 0.0}
    valid = 0
    for ex in examples:
        predicted = predict(ex.profile)
        if predicted is None:
            continue  # invalid output scores zero
        valid += 1
        predicted = predicted[:k]
        actual = [t["arc_code"] for t in ex.target]
        p, r, f = _prf(predicted, actual)
        ps, rs, fs = _prf([c[:4] for c in predicted], [c[:4] for c in actual])
        for key, value in zip(totals, (p, r, f, ps, rs, fs)):
            totals[key] += value
    n = len(examples)
    return {
        "examples": n, "k": k, "valid_output_rate": round(valid / n, 3) if n else 0.0,
        **{f"{key}@{k}": round(value / n, 4) if n else 0.0 for key, value in totals.items()},
    }


def llm_predictor(provider: Any, model: str) -> Callable[[dict[str, Any]], list[str] | None]:
    def predict(profile: dict[str, Any]) -> list[str] | None:
        try:
            text = provider.generate(model, SYSTEM_INSTRUCTION, render_profile(profile))
        except Exception:
            return None
        parsed = parse_output(text)
        return [r.arc_code for r in parsed.recommendations] if parsed else None
    return predict


def run_evaluation(k: int = 5, provider: Any = None, models: dict[str, str] | None = None,
                   limit: int | None = None) -> dict[str, Any]:
    train = load_examples("train")
    results: dict[str, Any] = {}
    for recommender in (PopularityRecommender(train), SimilarPlantRecommender(train)):
        results[recommender.name] = score(
            lambda profile, r=recommender: [t["arc_code"] for t in r.recommend(profile, k)], k=k, limit=limit)
    for label, model in (models or {}).items():
        results[label] = score(llm_predictor(provider, model), k=k, limit=limit)
        results[label]["model"] = model
    report = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "split": "test",
              "results": results}
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = report["created_at"].replace(":", "").replace("-", "")[:15]
    (REPORT_DIR / f"evaluation_{stamp}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
