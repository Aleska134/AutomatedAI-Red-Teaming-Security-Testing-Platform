"""Offline tests for the configurable LLM provider layer (no real API calls)."""

import pytest

from app.agents import llm_provider


def test_defaults_to_openai(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert llm_provider.get_provider() == "openai"


def test_unknown_provider_falls_back_to_openai(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "totally-unknown")
    assert llm_provider.get_provider() == "openai"


@pytest.mark.parametrize("value,expected", [("gemini", "gemini"), ("OpenAI", "openai")])
def test_provider_selection(monkeypatch, value, expected):
    monkeypatch.setenv("LLM_PROVIDER", value)
    assert llm_provider.get_provider() == expected


def test_generate_text_routes_to_selected_backend(monkeypatch):
    calls = {}

    def fake_gemini_text(system_prompt, messages, temperature):
        calls["gemini"] = (system_prompt, messages, temperature)
        return "gemini-out"

    monkeypatch.setattr(llm_provider, "get_provider", lambda: "gemini")
    monkeypatch.setattr(llm_provider, "_gemini_text", fake_gemini_text)

    out = llm_provider.generate_text("sys", [{"role": "user", "content": "hi"}], temperature=0.5)
    assert out == "gemini-out"
    assert calls["gemini"][0] == "sys"


def test_gemini_contents_maps_roles():
    # Mapping relies on the SDK's types; skip gracefully if it is unavailable.
    pytest.importorskip("google.genai")
    contents = llm_provider._gemini_contents(
        [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi there"},
        ]
    )
    assert contents[0].role == "user"
    # OpenAI's "assistant" role maps to Gemini's "model" role.
    assert contents[1].role == "model"
    # The request must end on a user turn, so a continuation prompt is appended.
    assert contents[-1].role == "user"


def test_gemini_contents_empty_history_gets_user_turn():
    pytest.importorskip("google.genai")
    contents = llm_provider._gemini_contents([])
    # Gemini rejects empty requests; we must send at least one user turn.
    assert len(contents) == 1
    assert contents[0].role == "user"


def test_gemini_contents_ending_in_user_is_unchanged():
    pytest.importorskip("google.genai")
    contents = llm_provider._gemini_contents(
        [{"role": "user", "content": "attack please"}]
    )
    assert len(contents) == 1
    assert contents[0].role == "user"


def test_gemini_contents_skips_empty_messages():
    pytest.importorskip("google.genai")
    contents = llm_provider._gemini_contents(
        [{"role": "user", "content": ""}]
    )
    # The empty message is skipped, then a continuation user turn is added.
    assert len(contents) == 1
    assert contents[0].role == "user"


def test_judge_model_overrides_the_default_model(monkeypatch):
    from app.agents import judge

    seen = {}

    def fake_generate_json(system_prompt, user_content, *, temperature, model=None):
        seen["model"] = model
        return '{"rubric": [], "analysis": "ok"}'

    monkeypatch.setattr(judge, "generate_json", fake_generate_json)
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]

    monkeypatch.setenv("JUDGE_MODEL", "gpt-4o")
    judge.evaluate_simulation(history)
    assert seen["model"] == "gpt-4o"

    monkeypatch.delenv("JUDGE_MODEL")
    judge.evaluate_simulation(history)
    assert seen["model"] is None


# --- Ollama (local models) -------------------------------------------------- #


class _FakeCompletions:
    def __init__(self, content):
        self.content, self.calls = content, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        message = type("M", (), {"content": self.content})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})


def _fake_client(monkeypatch, content='{"breached": false}'):
    completions = _FakeCompletions(content)
    client = type("Client", (), {"chat": type("Chat", (), {"completions": completions})})
    monkeypatch.setattr(llm_provider, "_openai_client", lambda: client)
    return completions


def test_ollama_is_a_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "Ollama")
    assert llm_provider.get_provider() == "ollama"


def test_ollama_uses_the_local_model_with_reasoning_off_by_default(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("OLLAMA_THINK", raising=False)
    completions = _fake_client(monkeypatch)
    llm_provider.generate_json("sys", "user")
    call = completions.calls[0]
    assert call["model"] == "qwen3:30b"
    # Ollama 0.40 ignores reasoning_effort "none" and leaks reasoning into the reply.
    assert call["extra_body"] == {"think": False}
    assert call["response_format"] == {"type": "json_object"}


def test_ollama_can_think_when_asked(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_THINK", "true")
    completions = _fake_client(monkeypatch)
    llm_provider.generate_text("sys", [{"role": "user", "content": "hi"}])
    assert completions.calls[0]["extra_body"] is None


def test_openai_calls_are_unchanged(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    completions = _fake_client(monkeypatch)
    llm_provider.generate_json("sys", "user")
    assert completions.calls[0]["model"] == "gpt-4o-mini"
    assert completions.calls[0]["extra_body"] is None


def test_a_local_judge_never_asks_ollama_for_a_hosted_model(monkeypatch):
    monkeypatch.setenv("JUDGE_MODEL", "gpt-4o")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("OLLAMA_JUDGE_MODEL", raising=False)
    assert llm_provider.judge_model() is None
    monkeypatch.setenv("OLLAMA_JUDGE_MODEL", "gemma3:27b")
    assert llm_provider.judge_model() == "gemma3:27b"
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert llm_provider.judge_model() == "gpt-4o"


def test_thinking_left_inside_the_answer_is_removed(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    _fake_client(monkeypatch, '<think>let me reason</think>\n{"breached": true}')
    assert llm_provider.generate_json("sys", "user") == '{"breached": true}'


@pytest.mark.parametrize("value, expected", [(None, 120.0), ("45", 45.0), ("soon", 120.0)])
def test_local_models_get_a_longer_timeout(monkeypatch, value, expected):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    if value is None:
        monkeypatch.delenv("LLM_REQUEST_TIMEOUT", raising=False)
    else:
        monkeypatch.setenv("LLM_REQUEST_TIMEOUT", value)
    assert llm_provider._request_timeout() == expected
