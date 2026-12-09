"""Tests for the experimental llama.ttf Brain provider boundary."""

import stat
from dataclasses import replace

import pytest

from body_of_secrets.brain import Engine
from body_of_secrets.brain import providers
from body_of_secrets.brain.providers import HarfBuzzWasmProvider


def make_runner(tmp_path, body):
    runner = tmp_path / "llama-ttf-bridge"
    runner.write_text("#!/usr/bin/env python3\n" + body, encoding="utf-8")
    runner.chmod(runner.stat().st_mode | stat.S_IXUSR)
    return runner


def test_bridge_round_trip_uses_json_and_returns_text(tmp_path):
    runner = make_runner(
        tmp_path,
        "import json, sys\n"
        "request = json.load(sys.stdin)\n"
        "assert request == {'system': 'system prompt', 'user': 'question'}\n"
        "print(json.dumps({'text': 'local answer'}))\n",
    )
    provider = HarfBuzzWasmProvider(str(runner))
    assert provider.complete("system prompt", "question") == "local answer"


def test_bridge_does_not_inherit_application_api_keys(tmp_path, monkeypatch):
    runner = make_runner(
        tmp_path,
        "import json, os\n"
        "text = 'secret-present' if 'OPENAI_API_KEY' in os.environ else 'clean'\n"
        "print(json.dumps({'text': text}))\n",
    )
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-leak")
    assert HarfBuzzWasmProvider(str(runner)).complete("s", "u") == "clean"


def test_bridge_requires_absolute_executable_path():
    with pytest.raises(ValueError, match="absolute path"):
        HarfBuzzWasmProvider("relative/runner")


def test_bridge_rejects_missing_executable(tmp_path):
    with pytest.raises(RuntimeError, match="non-symlink executable regular file"):
        HarfBuzzWasmProvider(str(tmp_path / "missing"))


def test_bridge_rejects_invalid_json(tmp_path):
    runner = make_runner(tmp_path, "print('not-json')\n")
    with pytest.raises(RuntimeError, match="invalid JSON"):
        HarfBuzzWasmProvider(str(runner)).complete("s", "u")


def test_bridge_rejects_empty_response_text(tmp_path):
    runner = make_runner(
        tmp_path, "import json\nprint(json.dumps({'text': '  '}))\n"
    )
    with pytest.raises(RuntimeError, match="non-empty text"):
        HarfBuzzWasmProvider(str(runner)).complete("s", "u")


def test_bridge_rejects_nonzero_exit(tmp_path):
    runner = make_runner(
        tmp_path,
        "import sys\n"
        "sys.stderr.write('bridge failed')\n"
        "sys.exit(7)\n",
    )
    with pytest.raises(RuntimeError, match="status 7"):
        HarfBuzzWasmProvider(str(runner)).complete("s", "u")


def test_bridge_rejects_oversized_input(tmp_path):
    runner = make_runner(
        tmp_path, "import json\nprint(json.dumps({'text': 'unused'}))\n"
    )
    provider = HarfBuzzWasmProvider(str(runner))
    with pytest.raises(ValueError, match="input limit"):
        provider.complete("x" * provider.MAX_INPUT_CHARS, "u")


def test_brain_uses_llama_ttf_only_when_explicitly_selected(tmp_path, monkeypatch):
    runner = make_runner(
        tmp_path,
        "import json\n"
        "print(json.dumps({'text': 'experimental answer\\nTRUTH_STATUS: UNKNOWN'}))\n",
    )
    monkeypatch.setattr(
        providers,
        "SETTINGS",
        replace(
            providers.SETTINGS,
            preferred_provider="llama_ttf",
            llama_ttf_runner=str(runner),
        ),
    )
    answer = Engine().ask(
        "unmatched test question 98431", mode="HYBRID", use_archive=False
    )
    assert answer.mode == "HYBRID"
    assert answer.answer == "experimental answer"
    assert answer.classical is False


def test_brain_never_uses_provider_in_classical_archive_or_auto(tmp_path, monkeypatch):
    def forbidden_provider():
        raise AssertionError("offline mode attempted provider discovery")

    from body_of_secrets.brain import engine as engine_module

    monkeypatch.setattr(engine_module, "default_provider", forbidden_provider)
    for mode in ("CLASSICAL", "ARCHIVE", "AUTO"):
        answer = Engine(require_llm=True).ask(
            "zzqx unmatched gibberish question 12345", mode=mode
        )
        assert answer.classical is True
