"""Non-LLM recommenders, used as evaluation baselines and as the fallback
when no fine-tuned model is configured.

* ``PopularityRecommender``: the most frequently recommended measures in the
  training split.
* ``SimilarPlantRecommender``: k-nearest training plants by energy profile;
  measures are voted by similarity. Its output is traceable: every measure
  lists the training assessments that support it.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import math
import re
from typing import Any

import numpy as np

from finetune.itac_dataset import Example


SUBSECTORS = {
    "mill": ("331110", "331111", "331112", "3312", "3313"),
    "pipe": ("331210", "3317"),
    "rolling": ("331221", "3316"),
    "wire": ("331222", "3315"),
    "foundry": ("331511", "331512", "331513", "3321", "3322", "3324", "3325"),
}


def subsector(industry: str) -> str:
    match = re.search(r"\((?:NAICS|SIC) (\d+)\)", industry or "")
    code = match.group(1) if match else ""
    # NAICS (6 digits) and SIC (4 digits) overlap textually (NAICS 331513 vs SIC 3315),
    # so compare only against codes of the same system.
    for name, codes in SUBSECTORS.items():
        if code in codes:
            return name
    if len(code) == 6:
        for name, codes in SUBSECTORS.items():
            if any(len(c) == 6 and code[:5] == c[:5] for c in codes):
                return name
    return "other"


def features(profile: dict[str, Any]) -> list[float]:
    energy = profile.get("energy", {})
    gj = {k: (v.get("gj") or 0.0) for k, v in energy.items()}
    total = sum(gj.values()) or 1.0
    other = total - gj.get("electricity", 0.0) - gj.get("natural_gas", 0.0)
    sector = subsector(profile.get("industry", ""))
    return [
        math.log1p(gj.get("electricity", 0.0)),
        math.log1p(gj.get("natural_gas", 0.0)),
        math.log1p(max(other, 0.0)),
        gj.get("electricity", 0.0) / total,
        gj.get("natural_gas", 0.0) / total,
        math.log1p(profile.get("operating_hours_per_year") or 0.0),
        math.log1p(profile.get("employees") or 0.0),
        *[2.0 if sector == name else 0.0 for name in (*SUBSECTORS, "other")],
    ]


class PopularityRecommender:
    name = "popularity_baseline"

    def __init__(self, train: list[Example]) -> None:
        counts: Counter[str] = Counter(t["arc_code"] for ex in train for t in ex.target)
        lookup = {t["arc_code"]: t for ex in train for t in ex.target}
        self.ranked = [lookup[c] for c, _ in counts.most_common()]

    def recommend(self, profile: dict[str, Any], k: int = 8) -> list[dict[str, Any]]:
        return [dict(t) for t in self.ranked[:k]]


class SimilarPlantRecommender:
    name = "similar_plants_knn"

    def __init__(self, train: list[Example], neighbours: int = 15) -> None:
        self.train = train
        self.neighbours = neighbours
        matrix = np.array([features(ex.profile) for ex in train], dtype=float)
        self.mean = matrix.mean(axis=0)
        self.std = matrix.std(axis=0)
        self.std[self.std == 0] = 1.0
        self.matrix = (matrix - self.mean) / self.std

    def recommend(self, profile: dict[str, Any], k: int = 8) -> list[dict[str, Any]]:
        vector = (np.array(features(profile)) - self.mean) / self.std
        distances = np.linalg.norm(self.matrix - vector, axis=1)
        nearest = distances.argsort()[: self.neighbours]
        scores: dict[str, float] = defaultdict(float)
        support: dict[str, list[str]] = defaultdict(list)
        lookup: dict[str, dict[str, Any]] = {}
        for index in nearest:
            example = self.train[index]
            weight = 1.0 / (1.0 + float(distances[index]))
            for rank, target in enumerate(example.target):
                code = target["arc_code"]
                scores[code] += weight / (1 + 0.15 * rank)  # engineers' ranking matters a little
                support[code].append(example.id)
                lookup[code] = target
        ranked = sorted(scores, key=lambda c: -scores[c])[:k]
        return [{**lookup[c], "support_assessments": support[c], "score": round(scores[c], 3)} for c in ranked]
