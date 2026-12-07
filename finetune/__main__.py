"""Fine-tuning pipeline CLI.

    python -m finetune prepare            # build + validate train/validation/test from ITAC
    python -m finetune validate           # re-validate the JSONL files
    python -m finetune submit [--dry-run] # upload to Cloud Storage and start a Vertex tuning job
    python -m finetune status [JOB_ID]    # poll; on success the model becomes the recommender
    python -m finetune evaluate [--tuned] [--base] [--limit N]

Configuration comes from environment variables (see .env.example); nothing
secret is written to the repository.
"""

from __future__ import annotations

import argparse
import json
import os
import time

from dotenv import load_dotenv

from finetune import registry
from finetune.itac_dataset import DERIVED_DIR
from finetune.prepare import prepare, split_path
from finetune.validate_dataset import validate_splits


DEFAULT_BASE_MODEL = "gemini-3.5-flash"  # Google's documented SFT example model; override with CARBONLENS_FT_BASE_MODEL


def _print(data: object) -> None:
    print(json.dumps(data, indent=2, default=str))


def cmd_prepare(_: argparse.Namespace) -> None:
    manifest = prepare()
    _print({"build_stats": manifest["build_stats"], "files": manifest["files"], "validation_ok": manifest["validation"]["ok"],
            "leakage": manifest["validation"]["leakage"]})


def cmd_validate(_: argparse.Namespace) -> None:
    _print(validate_splits({s: split_path(s) for s in ("train", "validation")}))


def cmd_submit(args: argparse.Namespace) -> None:
    from finetune.providers import get_provider

    check = validate_splits({s: split_path(s) for s in ("train", "validation")})
    if not check["ok"]:
        _print(check)
        raise SystemExit("Dataset validation failed; not submitting.")
    manifest = json.loads((DERIVED_DIR / "manifest.json").read_text(encoding="utf-8"))
    base_model = args.base_model or os.environ.get("CARBONLENS_FT_BASE_MODEL", DEFAULT_BASE_MODEL)
    hyper = {"epoch_count": args.epochs, "learning_rate_multiplier": args.lr_multiplier, "adapter_size": args.adapter_size}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    plan = {"base_model": base_model, "hyperparameters": hyper,
            "train": manifest["files"]["train.vertex"], "validation": manifest["files"]["validation.vertex"],
            "display_name": f"carbonlens-steel-recs-{stamp}"}
    if args.dry_run:
        _print({"dry_run": True, **plan})
        return
    provider = get_provider()
    train_uri = provider.upload(split_path("train"), f"carbonlens/{stamp}/train.vertex.jsonl")
    validation_uri = provider.upload(split_path("validation"), f"carbonlens/{stamp}/validation.vertex.jsonl")
    job = provider.submit(base_model, train_uri, validation_uri, plan["display_name"], hyper)
    registry.record_job(job, {"train": plan["train"]["sha256"], "validation": plan["validation"]["sha256"],
                              "source_itac": manifest["source"]["sha256"]}, hyper)
    _print(job.model_dump())


def cmd_status(args: argparse.Namespace) -> None:
    from finetune.providers import get_provider

    reg = registry.load()
    job_id = args.job_id or (reg["jobs"][-1]["job_id"] if reg["jobs"] else None)
    if not job_id:
        raise SystemExit("No job recorded; run `python -m finetune submit` first.")
    provider = get_provider()
    while True:
        job = provider.status(job_id)
        reg = registry.update_job(job)
        print(f"{time.strftime('%H:%M:%S')} {job.raw_state} ({job.state})" + (f" error: {job.error}" if job.error else ""))
        if not args.wait or job.state in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(60)
    _print({"job": job.model_dump(), "recommendation_model": reg.get("recommendation_model")})


def cmd_evaluate(args: argparse.Namespace) -> None:
    from finetune.evaluate import run_evaluation

    models: dict[str, str] = {}
    provider = None
    if args.tuned or args.base:
        from finetune.providers import get_provider

        provider = get_provider()
        active = registry.active_model()
        if args.tuned:
            if not active:
                raise SystemExit("No tuned model is active yet (see `python -m finetune status`).")
            models["fine_tuned"] = active["model"]
        if args.base:
            models["base_model_untuned"] = (active or {}).get("base_model") or os.environ.get(
                "CARBONLENS_FT_BASE_MODEL", DEFAULT_BASE_MODEL)
    report = run_evaluation(k=args.k, provider=provider, models=models, limit=args.limit)
    if "fine_tuned" in report["results"]:
        reg = registry.load()
        reg["recommendation_model"]["evaluation"] = report["results"]
        registry.save(reg)
    _print(report)


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="python -m finetune")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare").set_defaults(fn=cmd_prepare)
    sub.add_parser("validate").set_defaults(fn=cmd_validate)
    submit = sub.add_parser("submit")
    submit.add_argument("--dry-run", action="store_true", help="validate and show the job without uploading")
    submit.add_argument("--base-model")
    submit.add_argument("--epochs", type=int)
    submit.add_argument("--lr-multiplier", type=float)
    submit.add_argument("--adapter-size", choices=["ADAPTER_SIZE_ONE", "ADAPTER_SIZE_TWO", "ADAPTER_SIZE_FOUR",
                                                   "ADAPTER_SIZE_EIGHT", "ADAPTER_SIZE_SIXTEEN"])
    submit.set_defaults(fn=cmd_submit)
    status = sub.add_parser("status")
    status.add_argument("job_id", nargs="?")
    status.add_argument("--wait", action="store_true", help="poll every 60 s until the job ends")
    status.set_defaults(fn=cmd_status)
    evaluate = sub.add_parser("evaluate")
    evaluate.add_argument("--tuned", action="store_true", help="also evaluate the active fine-tuned model")
    evaluate.add_argument("--base", action="store_true", help="also evaluate the untuned base model")
    evaluate.add_argument("--k", type=int, default=5)
    evaluate.add_argument("--limit", type=int)
    evaluate.set_defaults(fn=cmd_evaluate)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
