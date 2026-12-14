"""Sensory subsystem contracts and adapters."""

from .conflict_reporting import (
    ConflictReport,
    FeatureDisagreement,
    report_feature_disagreements,
)
from .events import SCHEMA_VERSION, SensoryEvent
from .temporal_alignment import (
    TemporalAlignment,
    TemporalAssociation,
    align_cross_modal_events,
)

__all__ = [
    "SCHEMA_VERSION",
    "SensoryEvent",
    "TemporalAlignment",
    "TemporalAssociation",
    "align_cross_modal_events",
    "ConflictReport",
    "FeatureDisagreement",
    "report_feature_disagreements",
]
