"""Tests for the experimental llama.ttf Brain provider boundary."""

import json
import os
import stat

import pytest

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
        "print(json.dumps({'text': 'secret-present' if 'OPENAI_API_KEY' in os.environ else 'clean'}))\n",
    )
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-leak")
    assert HarfBuzzWasmProvider(str(runner)).complete("s", "u") == "clean"


def test_bridge_requires_absolute_executable_path(tmp_path):
    with pytest.raises(ValueError, match="absolute path"):
        HarfBuzzWasmProvider("relative/runner")


def test_bridge_rejects_missing_executable(tmp_path):
    with pytest.raises(RuntimeError, match="not an executable"):
        HarfBuzzWasmProvider(str(tmp_path / "missing"))


def test_bridge_rejects_invalid_json(tmp_path):
    runner = make_runner(tmp_path, "print('not-json')\n")
    with pytest.raises(RuntimeError, match="invalid JSON"):
        HarfBuzzWasmProvider(str(runner)).complete("s", "u")


def test_bridge_rejects_empty_response_text(tmp_path):
    runner = make_runner(tmp_path, "print(json.dumps({'text': '  '}))\n")
    with pytest.raises(RuntimeError, match="non-empty text"):
        HarfBuzzWasmProvider(str(runner)).complete("s", "u")


def test_bridge_rejects_nonzero_exit(tmp_path):
    runner = make_runner(tmp_path, "import sys\nsys.stderr.write('bridge failed')\nsys.exit(7)\n")
    with pytest.raises(RuntimeError, match="status 7"):
        HarfBuzzWasmProvider(str(runner)).complete("s", "u")


def test_bridge_rejects_oversized_input(tmp_path):
    runner = make_runner(tmp_path, "print(json.dumps({'text': 'unused'}))\n")
    provider = HarfBuzzWasmProvider(str(runner))
    with pytest.raises(ValueError, match="input limit"):
        provider.complete("x" * provider.MAX_INPUT_CHARS, "u")
