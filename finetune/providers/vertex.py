"""Google Vertex AI (Gemini) supervised tuning via the google-genai SDK.

Verified on 2026-12-06 against Google's "Tune Gemini models by using
supervised fine-tuning" docs and the installed google-genai 3.7.0 SDK:

* Client: ``genai.Client(enterprise=True, project=..., location=...)``; the SDK
  also reads GOOGLE_GENAI_USE_ENTERPRISE / GOOGLE_CLOUD_PROJECT /
  GOOGLE_CLOUD_LOCATION. Auth uses Google Application Default Credentials.
* Datasets must be JSONL in Cloud Storage (gs://...).
* ``client.tunings.tune(base_model=..., training_dataset=TuningDataset(gcs_uri=...),
  config=CreateTuningJobConfig(tuned_model_display_name=..., validation_dataset=
  TuningValidationDataset(gcs_uri=...), epoch_count=..., learning_rate_multiplier=...,
  adapter_size=...))``
* ``client.tunings.get(name=...)``; states are ``JOB_STATE_*``; the result is in
  ``tuning_job.tuned_model.model`` and ``.endpoint``.
* Gemini 3.x tuning runs in the ``us`` / ``eu`` multi-regions; Gemini 2.5 uses a
  regional location such as ``us-central1``.
* Google recommends a low thinking budget/level for tuned task models.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from finetune.providers.base import FineTuneProvider, TuningJob


_STATE_MAP = {
    "JOB_STATE_QUEUED": "pending", "JOB_STATE_PENDING": "pending", "JOB_STATE_RUNNING": "running",
    "JOB_STATE_UPDATING": "running", "JOB_STATE_PAUSED": "running", "JOB_STATE_CANCELLING": "running",
    "JOB_STATE_SUCCEEDED": "succeeded", "JOB_STATE_PARTIALLY_SUCCEEDED": "failed",
    "JOB_STATE_FAILED": "failed", "JOB_STATE_EXPIRED": "failed", "JOB_STATE_CANCELLED": "cancelled",
}


class VertexProvider(FineTuneProvider):
    name = "vertex"
    data_format = "vertex"

    def __init__(self, project: str | None = None, location: str | None = None,
                 bucket: str | None = None) -> None:
        self.project = project or os.environ.get("GOOGLE_CLOUD_PROJECT")
        self.location = location or os.environ.get("GOOGLE_CLOUD_LOCATION", "us")
        self.bucket = bucket or os.environ.get("CARBONLENS_GCS_BUCKET")
        if not self.project:
            raise RuntimeError("Set GOOGLE_CLOUD_PROJECT (see .env.example).")
        self._client = None

    @property
    def client(self) -> Any:
        if self._client is None:
            from google import genai

            self._client = genai.Client(enterprise=True, project=self.project, location=self.location)
        return self._client

    def upload(self, local_path: Path, remote_name: str) -> str:
        if not self.bucket:
            raise RuntimeError("Set CARBONLENS_GCS_BUCKET to a Cloud Storage bucket name for tuning data.")
        from google.cloud import storage

        blob = storage.Client(project=self.project).bucket(self.bucket).blob(remote_name)
        blob.upload_from_filename(str(local_path), content_type="application/jsonl")
        return f"gs://{self.bucket}/{remote_name}"

    def _to_job(self, job: Any) -> TuningJob:
        raw = getattr(job.state, "value", str(job.state)) if job.state is not None else None
        tuned = job.tuned_model
        error = getattr(job, "error", None)
        return TuningJob(
            provider=self.name, job_id=job.name, raw_state=raw, state=_STATE_MAP.get(raw or "", "unknown"),
            base_model=job.base_model,
            tuned_model=getattr(tuned, "model", None) if tuned else None,
            endpoint=getattr(tuned, "endpoint", None) if tuned else None,
            error=str(getattr(error, "message", error)) if error else None,
            details={"project": self.project, "location": self.location,
                     "tuning_data_stats": str(getattr(job, "tuning_data_stats", None) or "")[:2000]},
        )

    def submit(self, base_model: str, train_ref: str, validation_ref: str | None,
               display_name: str, hyperparameters: dict[str, Any]) -> TuningJob:
        from google.genai import types

        config = types.CreateTuningJobConfig(
            tuned_model_display_name=display_name,
            validation_dataset=types.TuningValidationDataset(gcs_uri=validation_ref) if validation_ref else None,
            **{k: v for k, v in hyperparameters.items()
               if k in ("epoch_count", "learning_rate_multiplier", "adapter_size") and v is not None},
        )
        job = self.client.tunings.tune(
            base_model=base_model, training_dataset=types.TuningDataset(gcs_uri=train_ref), config=config,
        )
        return self._to_job(job)

    def status(self, job_id: str) -> TuningJob:
        return self._to_job(self.client.tunings.get(name=job_id))

    def generate(self, model: str, system: str, prompt: str, temperature: float = 0.0) -> str:
        from google.genai import types

        response = self.client.models.generate_content(
            model=model, contents=prompt,
            config=types.GenerateContentConfig(system_instruction=system, temperature=temperature,
                                               response_mime_type="application/json"),
        )
        return response.text or ""
