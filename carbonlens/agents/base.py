"""Agent base: every agent works on pipeline Results and returns plain dicts (no numbers from the LLM)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AgentOutput:
    agent: str
    text: str
    mode: str = "template"                 # template | ai
    numbers_used: list[str] = field(default_factory=list)
    data: dict = field(default_factory=dict)


class Agent:
    name = "agent"

    def __init__(self, results):
        self.res = results
