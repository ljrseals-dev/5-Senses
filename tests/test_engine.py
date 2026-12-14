"""Integration tests for provider and execution-mode isolation."""

import pytest

from body_of_secrets.brain import Engine
from body_of_secrets.brain import engine as engine_module
from body_of_secrets.brain.modes import get_mode
from body_of_secrets.brain.providers import CallableProvider


def fake_complete(system: str, user: str) -> str:
    return (
        "This is a test answer grounded in classical principles [CONSENSUS].\n\n"
        "TRUTH_STATUS: CONSENSUS"
    )


def test_provider_modes_can_use_injected_provider():
    engine = Engine(provider=CallableProvider(fake_complete))
    answer = engine.ask("An unmatched question with no expert rule", mode="HYBRID")

    assert answer.mode == "HYBRID"
    assert answer.truth_status == "UNKNOWN"
    assert answer.provider_declared_truth_status == "CONSENSUS"
    assert answer.classical is False
    assert len(answer.evidence) >= 1


@pytest.mark.parametrize("mode", ["CLASSICAL", "ARCHIVE", "AUTO"])
def test_offline_modes_never_resolve_default_provider(monkeypatch, mode):
    def forbidden_provider():
        raise AssertionError("offline mode attempted provider discovery")

    monkeypatch.setattr(engine_module, "default_provider", forbidden_provider)
    answer = Engine(require_llm=True).ask(
        "zzqx unmatched gibberish question 12345", mode=mode
    )

    assert answer.truth_status == "UNKNOWN"
    assert answer.classical is True


def test_archive_mode_does_not_use_expert_rules_or_injected_provider():
    calls = []
    provider = CallableProvider(
        lambda system, user: calls.append((system, user)) or fake_complete(system, user)
    )
    answer = Engine(provider=provider).ask(
        "What is a Hopfield network?", mode="ARCHIVE"
    )

    assert answer.truth_status == "UNKNOWN"
    assert answer.sources == []
    assert "No relevant" in answer.answer
    assert calls == []


def test_classical_expert_rule_answers_without_provider():
    answer = Engine(provider=CallableProvider(fake_complete)).ask(
        "What is a Hopfield network?", mode="CLASSICAL"
    )

    assert answer.mode == "CLASSICAL"
    assert answer.classical is True
    assert "Hopfield" in answer.answer


def test_mode_provider_permissions_are_explicit():
    assert get_mode("CLASSICAL").allows_provider is False
    assert get_mode("ARCHIVE").allows_provider is False
    assert get_mode("RESEARCH").allows_provider is True
    assert get_mode("AUDIT").allows_provider is True
    assert get_mode("HYBRID").allows_provider is True


@pytest.mark.parametrize("declared", ["OFFICIAL", "CONSENSUS", "PLAUSIBLE", "SPECULATIVE"])
def test_provider_cannot_self_promote_system_truth_status(declared):
    provider = CallableProvider(
        lambda _system, _user: (
            "Generated claim [OFFICIAL].\n"
            f"TRUTH_STATUS: {declared}"
        )
    )
    answer = Engine(provider=provider).ask(
        "An unmatched question with no expert rule", mode="HYBRID"
    )

    assert answer.truth_status == "UNKNOWN"
    assert answer.provider_declared_truth_status == declared
    assert "TRUTH_STATUS" not in answer.answer


def test_provider_tag_markers_alone_do_not_establish_system_truth_status():
    provider = CallableProvider(
        lambda _system, _user: "Generated claim [OFFICIAL] [CONSENSUS]."
    )
    answer = Engine(provider=provider).ask(
        "An unmatched question with no expert rule", mode="HYBRID"
    )

    assert answer.truth_status == "UNKNOWN"
    assert answer.provider_declared_truth_status is None
    assert len(answer.evidence) == 2



def test_provider_artifact_provenance_is_carried_with_answer():
    provider = CallableProvider(fake_complete)
    provider.artifact_provenance = {
        "backend": "llama.cpp",
        "model_id": "test/model",
        "artifact_id": "test-q4km",
        "artifact_sha256": "a" * 64,
        "runtime_loaded_bytes_attested": False,
    }

    answer = Engine(provider=provider).ask(
        "An unmatched question with no expert rule", mode="HYBRID"
    )

    assert answer.provider_provenance["artifact_sha256"] == "a" * 64
    assert answer.provider_provenance["runtime_loaded_bytes_attested"] is False
