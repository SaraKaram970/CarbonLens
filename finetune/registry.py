"""Record of submitted tuning jobs and the model currently used for recommendations.

Stored in config/models.json (no secrets: only IDs and resource names).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from finetune.providers.base import TuningJob


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "config" / "models.json"


def load() -> dict[str, Any]:
    if REGISTRY_PATH.is_file():
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return {"recommendation_model": None, "jobs": []}


def save(registry: dict[str, Any]) -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(registry, indent=2), encoding="utf-8")


def record_job(job: TuningJob, dataset_manifest_sha: dict[str, str], hyperparameters: dict[str, Any]) -> None:
    registry = load()
    registry["jobs"].append({
        **job.model_dump(), "submitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "datasets": dataset_manifest_sha, "hyperparameters": hyperparameters,
    })
    save(registry)


def update_job(job: TuningJob) -> dict[str, Any]:
    """Refresh a job's state; when it has succeeded, make it the recommendation model."""
    registry = load()
    for entry in registry["jobs"]:
        if entry["job_id"] == job.job_id:
            entry.update(job.model_dump(exclude_none=True))
            entry["checked_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            if job.state == "succeeded" and job.endpoint:
                registry["recommendation_model"] = {
                    "provider": job.provider, "model": job.endpoint, "tuned_model": job.tuned_model,
                    "base_model": job.base_model, "job_id": job.job_id,
                    "activated_at": entry["checked_at"], "evaluation": None,
                }
    save(registry)
    return registry


def active_model() -> dict[str, Any] | None:
    return load().get("recommendation_model")
