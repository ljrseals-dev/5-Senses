"""Security regression tests for explicit music-teacher plugin selection."""

from types import SimpleNamespace

import pytest

from body_of_secrets.music import teacher


def test_teacher_plugin_requires_explicit_name(monkeypatch):
    def unexpected_entry_point_lookup():
        raise AssertionError("plugin discovery must not run without an explicit name")

    monkeypatch.setattr(teacher.importlib.metadata, "entry_points", unexpected_entry_point_lookup)
    with pytest.raises(ValueError, match="explicitly specified"):
        teacher.load_teacher_plugin()


def test_teacher_plugin_loads_only_the_named_entry_point(monkeypatch):
    loaded = []

    class EntryPoint:
        def __init__(self, name):
            self.name = name

        def load(self):
            loaded.append(self.name)
            return lambda: "selected-plugin"

    class EntryPoints:
        def select(self, *, group):
            assert group == "body_of_secrets.music_teachers"
            return [EntryPoint("unselected"), EntryPoint("approved")]

    monkeypatch.setattr(teacher.importlib.metadata, "entry_points", lambda: EntryPoints())
    assert teacher.load_teacher_plugin("approved") == "selected-plugin"
    assert loaded == ["approved"]


def test_teacher_plugin_rejects_unknown_name(monkeypatch):
    class EntryPoints:
        def select(self, *, group):
            assert group == "body_of_secrets.music_teachers"
            return []

    monkeypatch.setattr(teacher.importlib.metadata, "entry_points", lambda: EntryPoints())
    with pytest.raises(LookupError, match="no plugin named missing"):
        teacher.load_teacher_plugin("missing")
