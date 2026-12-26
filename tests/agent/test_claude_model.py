import pytest

from dispute_agent.model import BudgetExceeded, ClaudeModel, Intake, Verdict


class FakeChat:
    def __init__(self, parsed, error=None):
        self.parsed, self.error, self.seen = parsed, error, []

    def with_structured_output(self, schema, include_raw=False):
        outer = self

        class _R:
            def invoke(self, messages):
                outer.seen.append(messages)
                class Raw: usage_metadata = {"input_tokens": 10, "output_tokens": 5}
                return {"raw": Raw(), "parsed": outer.parsed, "parsing_error": outer.error}
        return _R()


def model(intake_parsed=None, verdict_parsed=None, **kw):
    chats = {"agent-m": FakeChat(intake_parsed), "verifier-m": FakeChat(verdict_parsed)}
    return ClaudeModel("agent-m", "verifier-m", chat_factory=lambda name: chats[name], **kw), chats


def test_intake_and_usage_recorded():
    m, chats = model(Intake(dispute_type="estimated_read", confidence=0.8, vulnerability_signals=False))
    assert m.extract_intake("hello").dispute_type == "estimated_read"
    assert m.usage == [{"input_tokens": 10, "output_tokens": 5}]
    assert "<customer_message>" in chats["agent-m"].seen[0][1][1]  # message is fenced as data


def test_same_model_for_agent_and_verifier_is_refused():
    with pytest.raises(ValueError):
        ClaudeModel("x", "x", chat_factory=lambda n: None)


def test_unparsed_output_is_an_error_not_a_guess():
    m, _ = model(None)
    with pytest.raises(ValueError):
        m.extract_intake("hello")


def test_call_budget_stops_runaway_spend():
    m, _ = model(Verdict(result="Pass"), Verdict(result="Pass"), max_calls=1)
    m.verify({"a": 1})
    with pytest.raises(BudgetExceeded):
        m.verify({"a": 1})


def test_missing_key_is_reported_without_echoing_anything(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY is not set"):
        ClaudeModel("a", "b")
