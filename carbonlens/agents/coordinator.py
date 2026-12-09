"""Coordinator: runs the pipeline and hands Results to the agents (one place the app talks to)."""
from __future__ import annotations

from carbonlens.agents import llm
from carbonlens.agents.data_collection_agent import DataCollectionAgent
from carbonlens.agents.explanation_agent import ExplanationAgent
from carbonlens.agents.recommendations_agent import RecommendationsAgent
from carbonlens.ingestion.loaders import RawUpload, load_upload
from carbonlens.pipeline import Overrides, default_input, run_upload


class Coordinator:
    def __init__(self, source=None, name: str | None = None, overrides: Overrides | None = None, upload: RawUpload | None = None):
        self.upload = upload or load_upload(source if source is not None else default_input(), name)
        self.results = run_upload(self.upload, overrides)
        self.data_agent = DataCollectionAgent(self.results)
        self.explainer = ExplanationAgent(self.results) if not self.results.meta.get("blocked") else None
        self.recommender = RecommendationsAgent(self.results)

    @staticmethod
    def llm_status() -> llm.LLMStatus:
        return llm.status()

    def ask(self, question: str, history: list[dict] | None = None, lang: str = "en"):
        return self.explainer.ask(question, history, lang=lang)
