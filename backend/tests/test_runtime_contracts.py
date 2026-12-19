"""Provider/model and external runtime adapter contract coverage.

These tests use deterministic fakes and never call a real provider or CLI. They
verify the wire contracts and availability matrix needed before live runs.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from app import config, llm, runtimes


def _configured(monkeypatch):
    monkeypatch.setattr(config, "FORCE_STUB", False)
    monkeypatch.setattr(config, "DEEPSEEK_API_KEY", "test-deepseek")
    monkeypatch.setattr(config, "DEEPSEEK_CHAT_MODEL", "deepseek-chat")
    monkeypatch.setattr(config, "DEEPSEEK_REASONER_MODEL", "deepseek-reasoner")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "test-anthropic")
    monkeypatch.setattr(config, "CLAUDE_SONNET_MODEL", "claude-sonnet-test")
    monkeypatch.setattr(config, "CLAUDE_OPUS_MODEL", "")
    monkeypatch.setattr(config, "CLAUDE_HAIKU_MODEL", "")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-openai")
    monkeypatch.setattr(config, "OPENAI_BASE_URL", "https://example.test/v1")
    monkeypatch.setattr(config, "OPENAI_MODEL", "test-model")
    monkeypatch.setattr(config, "DSH_RUNTIME_COMMAND", "")
    monkeypatch.setattr(config, "CLAUDE_AGENT_COMMAND", "")
    monkeypatch.setattr(config, "DEFAULT_MODEL_KEY", "deepseek-chat")


def test_provider_model_registry_and_runtime_availability(monkeypatch):
    _configured(monkeypatch)
    profiles = {profile.key: profile for profile in llm.model_profiles()}
    assert profiles["deepseek-chat"].available is True
    assert profiles["deepseek-chat"].provider == "deepseek"
    assert profiles["deepseek-reasoner"].available is True
    assert profiles["claude-sonnet"].available is True
    assert profiles["claude-opus"].available is False
    assert profiles["openai-compatible"].available is True
    assert profiles["openai-compatible"].provider == "openai-compatible"
    assert llm.preferred_model_key() == "deepseek-chat"

    runtime_profiles = {profile.key: profile for profile in runtimes.runtime_profiles()}
    assert runtime_profiles["native"].available is True
    assert "deepseek-chat" in runtime_profiles["native"].supported_models
    assert runtime_profiles["deepseek-harness"].available is False
    assert runtime_profiles["claude-agent"].available is False
    model, model_key = runtimes.preferred_runtime_model()
    assert (model, model_key) == ("native", "deepseek-chat")


def test_openai_compatible_wire_contract(monkeypatch):
    _configured(monkeypatch)
    calls: list[tuple[str, dict, dict]] = []

    def fake_post(url, payload, headers):
        calls.append((url, payload, headers))
        return {
            "model": "deepseek-chat",
            "choices": [
                {
                    "message": {
                        "content": '{"ok": true}',
                        "reasoning_content": "short reasoning",
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 11,
                "completion_tokens": 7,
                "total_tokens": 18,
                "completion_tokens_details": {"reasoning_tokens": 2},
            },
        }

    monkeypatch.setattr(llm, "_post_json", fake_post)
    result = llm.call_model("deepseek-chat", "system", "user", request_json=True)

    url, payload, headers = calls[0]
    assert url == "https://api.deepseek.com/chat/completions"
    assert payload["model"] == "deepseek-chat"
    assert payload["messages"][0] == {"role": "system", "content": "system"}
    assert payload["messages"][1] == {"role": "user", "content": "user"}
    assert payload["response_format"] == {"type": "json_object"}
    assert headers["Authorization"] == "Bearer test-deepseek"
    assert result.text == '{"ok": true}'
    assert result.reasoning == "short reasoning"
    assert result.prompt_tokens == 11
    assert result.completion_tokens == 7
    assert result.reasoning_tokens == 2
    assert result.total_tokens == 18
    assert result.token_source == "api"


def test_anthropic_wire_contract(monkeypatch):
    _configured(monkeypatch)
    calls: list[tuple[str, dict, dict]] = []

    def fake_post(url, payload, headers):
        calls.append((url, payload, headers))
        return {
            "model": "claude-sonnet-test",
            "content": [
                {"type": "text", "text": '{"ok": true}'},
                {"type": "thinking", "thinking": "considered"},
            ],
            "usage": {"input_tokens": 13, "output_tokens": 5},
        }

    monkeypatch.setattr(llm, "_post_json", fake_post)
    result = llm.call_model("claude-sonnet", "system", "user", request_json=False)

    url, payload, headers = calls[0]
    assert url == "https://api.anthropic.com/v1/messages"
    assert payload["model"] == "claude-sonnet-test"
    assert payload["system"] == "system"
    assert payload["messages"] == [{"role": "user", "content": "user"}]
    assert headers["x-api-key"] == "test-anthropic"
    assert result.text == '{"ok": true}'
    assert result.reasoning == "considered"
    assert result.prompt_tokens == 13
    assert result.completion_tokens == 5
    assert result.total_tokens == 18
    assert result.token_source == "api"


def _fake_external_script(tmp_path: Path) -> str:
    script = tmp_path / "fake_external_runtime.py"
    script.write_text(
        "import json, os, sys\n"
        "prompt = sys.stdin.read()\n"
        "payload = {\n"
        "    'prompt': prompt,\n"
        "    'model': os.environ.get('DEVBRAIN_MODEL'),\n"
        "    'runtime': os.environ.get('DEVBRAIN_EXTERNAL_RUNTIME'),\n"
        "}\n"
        "print(json.dumps({'result': json.dumps(payload)}))\n",
        encoding="utf-8",
    )
    return f'"{sys.executable}" "{script}"'


def test_external_runtime_adapters_read_stdin_and_normalize_json(tmp_path, monkeypatch):
    _configured(monkeypatch)
    monkeypatch.delenv("DEVBRAIN_MODEL", raising=False)
    command = _fake_external_script(tmp_path)
    monkeypatch.setattr(config, "DSH_RUNTIME_COMMAND", command)
    monkeypatch.setattr(config, "CLAUDE_AGENT_COMMAND", command)
    profiles = {profile.key: profile for profile in runtimes.runtime_profiles()}
    assert profiles["deepseek-harness"].available is True
    assert profiles["claude-agent"].available is True

    dsh_text, dsh_meta = runtimes.run_external_runtime(
        "deepseek-harness", "stage prompt", model_key="deepseek-chat"
    )
    dsh_payload = json.loads(dsh_text)
    assert dsh_payload["prompt"] == "stage prompt"
    assert dsh_payload["model"] == "deepseek-chat"
    assert dsh_payload["runtime"] == "deepseek-harness"
    assert dsh_meta["_command"] == command

    claude_text, _ = runtimes.run_external_runtime("claude-agent", "another prompt")
    claude_payload = json.loads(claude_text)
    assert claude_payload["prompt"] == "another prompt"
    assert claude_payload["runtime"] == "claude-agent"
    assert claude_payload["model"] is None


def test_external_output_envelopes_are_unwrapped():
    text, meta = runtimes._normalize_external_output(
        json.dumps({"type": "result", "result": '{"answer": 1}'})
    )
    assert text == '{"answer": 1}'
    assert meta["type"] == "result"
    text, meta = runtimes._normalize_external_output(json.dumps({"text": "plain"}))
    assert text == "plain"
    assert meta["text"] == "plain"
