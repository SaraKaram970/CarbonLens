"""Write split JSONL files, canonical examples, statistics and a manifest."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from finetune.formats import FORMATS
from finetune.itac_dataset import DERIVED_DIR, Example, build_examples, find_itac_file
from finetune.validate_dataset import validate_splits


SPLITS = ("train", "validation", "test")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def split_path(split: str, fmt: str = "vertex", out_dir: Path = DERIVED_DIR) -> Path:
    return out_dir / f"{split}.{fmt}.jsonl"


def canonical_path(split: str, out_dir: Path = DERIVED_DIR) -> Path:
    return out_dir / f"{split}.examples.jsonl"


def load_examples(split: str, out_dir: Path = DERIVED_DIR) -> list[Example]:
    with canonical_path(split, out_dir).open(encoding="utf-8") as handle:
        return [Example.model_validate_json(line) for line in handle if line.strip()]


def prepare(out_dir: Path = DERIVED_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    examples, info = build_examples()
    by_split = {s: [e for e in examples if e.split == s] for s in SPLITS}
    files: dict[str, Any] = {}
    for split, items in by_split.items():
        with canonical_path(split, out_dir).open("w", encoding="utf-8") as handle:
            for ex in items:
                handle.write(ex.model_dump_json() + "\n")
        for fmt, convert in FORMATS.items():
            # The test split is for evaluation only; never written in a provider training format.
            if split == "test":
                continue
            path = split_path(split, fmt, out_dir)
            with path.open("w", encoding="utf-8") as handle:
                for ex in items:
                    handle.write(json.dumps(convert(ex.profile, ex.target), ensure_ascii=False) + "\n")
            files[f"{split}.{fmt}"] = {"path": str(path.relative_to(out_dir.parents[2])), "sha256": _sha256(path),
                                       "examples": len(items)}
    (out_dir / "measure_stats.json").write_text(json.dumps(info["measure_stats"], indent=1), encoding="utf-8")
    validation = validate_splits({s: split_path(s, "vertex", out_dir) for s in ("train", "validation")})
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"file": find_itac_file().name, "sha256": _sha256(find_itac_file())},
        "build_stats": info["build_stats"],
        "split_ids": {s: [e.id for e in items] for s, items in by_split.items()},
        "files": files,
        "validation": validation,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest
