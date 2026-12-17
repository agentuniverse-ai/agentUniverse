"""Memory summary configuration failures should identify the missing agent."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agentuniverse.agent.agent_manager import AgentManager
from agentuniverse.agent.memory.memory import Memory
from agentuniverse.agent.memory.memory_storage.memory_storage_manager import MemoryStorageManager
from agentuniverse.agent.memory.memory_storage.ram_memory_storage import RamMemoryStorage
from agentuniverse.agent.memory.message import Message
from agentuniverse.agent.output_object import OutputObject
from agentuniverse.base.config.application_configer.application_config_manager import ApplicationConfigManager


@pytest.fixture
def history(monkeypatch):
    monkeypatch.setattr(
        ApplicationConfigManager(), "_ApplicationConfigManager__app_configer",
        SimpleNamespace(base_info_appname="summary_agent_test"),
    )
    monkeypatch.setattr(AgentManager(), "_instance_obj_map", {})
    monkeypatch.setattr(MemoryStorageManager(), "_instance_obj_map", {})
    storage = RamMemoryStorage(name="history", messages={})
    MemoryStorageManager().register(storage.get_instance_code(), storage)
    storage.add([
        Message(type="human", content="current question"),
        Message(type="summarize", content="previous summary"),
    ], session_id="session", agent_id="agent")
    return storage


@pytest.mark.parametrize("agent_name", ["missing_summary_agent", "memory_summarize_agent", None, ""])
def test_missing_summary_agent_reports_memory_and_configuration(history, agent_name):
    memory = Memory(
        name="conversation_memory", memory_retrieval_storage=history.name,
        summarize_agent_id=agent_name,
    )
    before = [message.model_dump() for message in history.get("session", "agent")]

    with pytest.raises(ValueError) as caught:
        memory.summarize_memory(session_id="session", agent_id="agent")

    message = str(caught.value)
    assert "conversation_memory" in message
    assert "memory_summarize_agent" in message
    assert "AGENT" in message
    assert "configuration" in message
    if agent_name:
        assert agent_name in message
    assert [message.model_dump() for message in history.get("session", "agent")] == before


def test_registered_summary_agent_receives_history_and_previous_summary(history):
    run = Mock(return_value=OutputObject({"output": "updated summary"}))
    summary_agent = SimpleNamespace(run=run, default_symbol=False)
    summary_agent.create_copy = lambda: summary_agent
    AgentManager().register("summary_agent_test.agent.local_summary_agent", summary_agent)
    memory = Memory(
        name="conversation_memory", memory_retrieval_storage=history.name,
        summarize_agent_id="local_summary_agent",
    )

    assert memory.summarize_memory(session_id="session", agent_id="agent") == "updated summary"

    run.assert_called_once()
    assert "current question" in run.call_args.kwargs["input"]
    assert run.call_args.kwargs["summarize_content"] == "previous summary"


def test_registered_summary_agent_failure_is_not_relabelled(history):
    failure = RuntimeError("summary generation failed")
    summary_agent = SimpleNamespace(run=Mock(side_effect=failure), default_symbol=False)
    summary_agent.create_copy = lambda: summary_agent
    AgentManager().register("summary_agent_test.agent.local_summary_agent", summary_agent)
    memory = Memory(
        memory_retrieval_storage=history.name, summarize_agent_id="local_summary_agent"
    )

    with pytest.raises(RuntimeError) as caught:
        memory.summarize_memory(session_id="session", agent_id="agent")

    assert caught.value is failure
