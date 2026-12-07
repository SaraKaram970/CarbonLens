import openpyxl
import pytest

from agents import data_collection_agent as dca
from agents import engine_bridge
from agents.data_collection_agent import DataCollectionAgent
from agents.engine_bridge import EngineUnavailable
from agents.memory import AgentMemory


def _workbook(path, rows):
    wb = openpyxl.Workbook()
    for row in [["Item", "Value", "Unit"], *rows]:
        wb.active.append(row)
    wb.save(path)
    return path


@pytest.fixture()
def no_engine(monkeypatch):
    def unavailable(*_, **__):
        raise EngineUnavailable("engine not merged")
    for name in ("validate", "run", "cn_row"):
        monkeypatch.setattr(engine_bridge, name, unavailable)


@pytest.fixture()
def fake_engine(monkeypatch):
    calls = {}

    def validate(payload):
        calls["validate"] = payload
        return []

    def run(payload, include_indirect=False):
        calls["run"] = payload
        return {"emissions_per_tonne_actual": 0.5}

    monkeypatch.setattr(engine_bridge, "validate", validate)
    monkeypatch.setattr(engine_bridge, "run", run)
    monkeypatch.setattr(engine_bridge, "cn_row", lambda code: {"cn_code": code})
    return calls


def _answer_all(agent, responses, by="tester"):
    for question in list(agent.state.open_questions):
        key = question.field or question.kind
        agent.answer(question.id, responses[key], by=by)


def test_agent_asks_for_missing_and_conflicting_values(tmp_path, no_engine):
    a = _workbook(tmp_path / "a.xlsx", [["Annual production", 1000, "t"], ["Natural gas", 90000, "m3"]])
    b = _workbook(tmp_path / "b.xlsx", [["Annual production", 1200, "t"]])
    agent = DataCollectionAgent.start([a, b], "plant", "2026", memory=AgentMemory(":memory:"))
    state = agent.run()
    assert state.status == "awaiting_user"
    kinds = {q.field: q.kind for q in state.open_questions}
    assert kinds["cn_code"] == "provide_value"
    assert kinds["production"] == "resolve_conflict"
    assert "natural_gas" not in kinds  # one clear value: proposed, not asked
    assert state.fields["year"].status == "proposed"  # taken from the task period
    assert [s.action for s in state.trace][:2] == ["read_document", "read_document"]


def test_full_cycle_with_approval_memory_and_engine(tmp_path, fake_engine):
    memory = AgentMemory(":memory:")
    doc = _workbook(tmp_path / "a.xlsx", [["Annual production", 1000, "t"], ["Natural gas", 90000, "m3"],
                                          ["Electricity consumption", 400000, "MWh"]])  # kWh mistaken as MWh
    agent = DataCollectionAgent.start([doc], "plant", "2026", memory=memory)
    agent.run()
    reasons = {q.field: q.reason for q in agent.state.open_questions}
    assert "Suspicious" in reasons["electricity"]
    _answer_all(agent, {"cn_code": {"value": "7208"}, "electricity": {"value": 400, "unit": "MWh"},
                        "shipment_tonnes": {"skip": True}})
    agent.run()
    assert [q.kind for q in agent.state.open_questions] == ["approve"]
    assert "run" not in fake_engine  # nothing reaches the calculation before approval
    _answer_all(agent, {"approve": {"approve": True}}, by="manager")
    state = agent.run()
    assert state.status == "completed"
    assert fake_engine["run"]["electricity"] == {"value": 400.0, "unit": "MWh"}
    assert memory.corrections_for("plant", "electricity")[0]["corrected"] == 400.0
    assert memory.recall_approved("plant", "production")[0]["approved_by"] == "manager"


def test_memory_values_are_suggestions_not_silent_defaults(tmp_path, no_engine):
    memory = AgentMemory(":memory:")
    memory.save_approved("plant", "2025", "cn_code", "7208", None, "earlier upload", "manager")
    doc = _workbook(tmp_path / "a.xlsx", [["Annual production", 1000, "t"], ["Natural gas", 90000, "m3"]])
    agent = DataCollectionAgent.start([doc], "plant", "2026", memory=memory)
    agent.run()
    field = agent.state.fields["cn_code"]
    assert field.status == "needs_confirmation" and field.selected.method == "memory"
    assert any(q.field == "cn_code" and q.kind == "confirm_value" for q in agent.state.open_questions)


def test_rejected_value_is_asked_again(tmp_path, fake_engine):
    doc = _workbook(tmp_path / "a.xlsx", [["Annual production", 1000, "t"], ["Natural gas", 90000, "m3"],
                                          ["CN code", "7208", None]])
    agent = DataCollectionAgent.start([doc], "plant", "2026", memory=AgentMemory(":memory:"))
    agent.run()
    _answer_all(agent, {"electricity": {"skip": True}, "shipment_tonnes": {"skip": True}})
    agent.run()
    approve = agent.state.open_questions[0]
    agent.answer(approve.id, {"approve": False, "reject": ["production"], "comment": "wrong year"})
    agent.run()
    assert [(q.kind, q.field) for q in agent.state.open_questions] == [("confirm_value", "production")]


def test_required_field_cannot_be_skipped_and_state_resumes(tmp_path, no_engine):
    doc = _workbook(tmp_path / "a.xlsx", [["Natural gas", 90000, "m3"]])
    agent = DataCollectionAgent.start([doc], "plant", "2026", memory=AgentMemory(":memory:"))
    agent.run()
    question = next(q for q in agent.state.open_questions if q.field == "production")
    with pytest.raises(ValueError):
        agent.answer(question.id, {"skip": True})
    saved = tmp_path / "state.json"
    agent.save(saved)
    resumed = DataCollectionAgent.load(saved, memory=AgentMemory(":memory:"))
    assert [q.id for q in resumed.state.open_questions] == [q.id for q in agent.state.open_questions]


def test_unreadable_file_is_reported_not_fatal(tmp_path, no_engine):
    bad = tmp_path / "scan.pdf"
    bad.write_bytes(b"%PDF-1.4 broken")
    agent = DataCollectionAgent.start([bad], "plant", "2026", memory=AgentMemory(":memory:"))
    state = agent.run()
    assert state.files[0].status == "failed" and state.files[0].messages
    assert state.status == "awaiting_user"


def test_max_steps_stop(tmp_path, no_engine):
    doc = _workbook(tmp_path / "a.xlsx", [["Natural gas", 90000, "m3"]])
    agent = DataCollectionAgent.start([doc], "plant", "2026", memory=AgentMemory(":memory:"), max_steps=1)
    assert agent.run().status == "stopped_max_steps"


def test_field_plan_matches_engine_contract():
    assert {n for n, role in dca.FIELD_PLAN.items() if role == "required"} == {"cn_code", "production", "natural_gas"}
