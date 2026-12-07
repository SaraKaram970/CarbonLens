"""Provider-neutral fine-tuning interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field


JobState = Literal["pending", "running", "succeeded", "failed", "cancelled", "unknown"]


class TuningJob(BaseModel):
    provider: str
    job_id: str
    state: JobState
    raw_state: str | None = None
    base_model: str | None = None
    tuned_model: str | None = None      # provider model resource
    endpoint: str | None = None         # what to pass as `model` when calling it
    error: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class FineTuneProvider(ABC):
    name: str
    data_format: str  # key in finetune.formats.FORMATS

    @abstractmethod
    def upload(self, local_path: Path, remote_name: str) -> str:
        """Upload a JSONL file; return the provider's reference (URI / file id)."""

    @abstractmethod
    def submit(self, base_model: str, train_ref: str, validation_ref: str | None,
               display_name: str, hyperparameters: dict[str, Any]) -> TuningJob:
        """Create a supervised tuning job."""

    @abstractmethod
    def status(self, job_id: str) -> TuningJob:
        """Fetch the job's current state."""

    @abstractmethod
    def generate(self, model: str, system: str, prompt: str, temperature: float = 0.0) -> str:
        """Call a (tuned or base) model and return its text reply."""
