"""Fine-tuning providers. Select with CARBONLENS_FT_PROVIDER (default: vertex)."""

from __future__ import annotations

import os

from finetune.providers.base import FineTuneProvider, TuningJob


def get_provider(name: str | None = None) -> FineTuneProvider:
    name = (name or os.environ.get("CARBONLENS_FT_PROVIDER") or "vertex").lower()
    if name == "vertex":
        from finetune.providers.vertex import VertexProvider

        return VertexProvider()
    raise ValueError(f"Unknown fine-tuning provider {name!r}. Implement FineTuneProvider to add one.")


__all__ = ["FineTuneProvider", "TuningJob", "get_provider"]
