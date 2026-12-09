import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def results():
    from carbonlens.pipeline import default_input, run_pipeline
    if not default_input().exists():
        import subprocess
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_reference_plant.py")], check=True)
    return run_pipeline()


@pytest.fixture(autouse=True)
def _offline_llm(request, monkeypatch):
    """Tests are hermetic: no network LLM calls (templates only) unless a test asks for the 'live_llm' marker."""
    if "live_llm" in request.keywords:
        return
    from carbonlens.agents import llm
    monkeypatch.setattr(llm, "_status", llm.LLMStatus(False, "test", "tests run offline", "none"))
    monkeypatch.setattr(llm, "_backend", None)
    monkeypatch.setattr(llm, "status", lambda force=False: llm._status)
