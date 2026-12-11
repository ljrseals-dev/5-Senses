"""Brain Engine — core language + reasoning loop.

CLASSICAL, ARCHIVE, and AUTO operate without external LLM providers.
ARCHIVE is document-only: it never uses expert rules or an LLM.
RESEARCH, AUDIT, and HYBRID may use an explicitly permitted provider.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from body_of_secrets import __version__, __disclaimer__
from body_of_secrets.archive import Archive
from body_of_secrets.expert import ExpertSystem, build_default_expert
from body_of_secrets.memory.hierarchical import HierarchicalMemoryAdapter
from .evidence import Evidence, extract_evidence
from .modes import get_mode
from .prompts import build_system, build_user_message
from .providers import LLMProvider, default_provider
from .truth_status import reconcile, strip_status_line


@dataclass
class Answer:
    question: str
    mode: str
    answer: str
    subject: str | None
    evidence: list[Evidence] = field(default_factory=list)
    truth_status: str = "UNKNOWN"
    sources: list[str] = field(default_factory=list)
    disclaimer: str = __disclaimer__
    version: str = __version__
    classical: bool = False


class Engine:
    """Main entry point for the Brain subsystem."""

    def __init__(
        self,
        provider: LLMProvider | None = None,
        archive: Archive | None = None,
        expert: ExpertSystem | None = None,
        *,
        require_llm: bool = False,
        hierarchical_memory: HierarchicalMemoryAdapter | None = None,
    ):
        self.archive = archive
        self.hierarchical_memory = hierarchical_memory
        self.expert = expert or build_default_expert()
        self._provider = provider
        self.require_llm = require_llm

    @property
    def provider(self) -> LLMProvider | None:
        if self._provider is not None:
            return self._provider
        if self.require_llm:
            return default_provider()
        try:
            return default_provider()
        except RuntimeError:
            return None

    def ask(
        self,
        question: str,
        *,
        mode: str = "CLASSICAL",
        subject: str | None = None,
        context: str | None = None,
        use_archive: bool = True,
        use_hierarchical_memory: bool = False,
        memory_budget: int = 256,
    ) -> Answer:
        if mode.upper() == "AUTO":
            mode_spec = get_mode("CLASSICAL")
        else:
            mode_spec = get_mode(mode)

        if use_hierarchical_memory and mode_spec.name.value == "ARCHIVE":
            raise ValueError("ARCHIVE mode is document-only and cannot use hierarchical memory.")
        if use_hierarchical_memory and self.hierarchical_memory is None:
            raise RuntimeError("Hierarchical memory was requested but no adapter is configured.")

        retrieved = ""
        sources: list[str] = []
        if use_archive and self.archive is not None and context is None:
            retrieved = self.archive.context_for_query(question, limit=3)
            if retrieved:
                context = retrieved
                for line in retrieved.splitlines():
                    if line.startswith("[") and "Source:" in line:
                        sources.append(line.split("Source:")[-1].split("|")[0].strip())

        if use_hierarchical_memory:
            memory_context = self.hierarchical_memory.search(question, budget=memory_budget)
            if memory_context.text:
                context = "\n\n".join(part for part in (context, memory_context.text) if part)
                sources.extend(memory_context.sources)

        # ARCHIVE is strict document-only. Caller-supplied context is not
        # treated as verified archive material because it has no source record.
        if mode_spec.name.value == "ARCHIVE":
            if not retrieved:
                return Answer(
                    question=question,
                    mode=mode_spec.name.value,
                    answer="No relevant, provenance-bearing documents were retrieved from the Archive.",
                    subject=subject,
                    truth_status="UNKNOWN",
                    sources=[],
                    classical=True,
                )
            return Answer(
                question=question,
                mode=mode_spec.name.value,
                answer="Retrieved Archive documents:\n\n" + retrieved,
                subject=subject,
                truth_status="UNKNOWN",
                sources=sources,
                classical=True,
            )

        # Expert rules are available in CLASSICAL, never in ARCHIVE.
        if mode_spec.name.value == "CLASSICAL":
            rule_hit = self.expert.first_match(question)
            if rule_hit and rule_hit.matched and rule_hit.output:
                answer_text = rule_hit.output
                if context:
                    answer_text += "\n\n(Additional retrieved context was available; hierarchical-memory entries, if present, are not independently verified.)"
                evidence = extract_evidence(answer_text)
                truth = reconcile(answer_text) if "TRUTH_STATUS:" in answer_text else (
                    evidence[0].tag if evidence else "CONSENSUS"
                )
                return Answer(
                    question=question,
                    mode=mode_spec.name.value,
                    answer=answer_text,
                    subject=subject,
                    evidence=evidence,
                    truth_status=truth,
                    sources=sources,
                    classical=True,
                )

        # Do not resolve the provider property unless this mode permits it.
        provider = self.provider if mode_spec.allows_provider else None
        if provider is None:
            if context:
                answer_text = (
                    "No matching expert rule and no LLM provider configured.\n\n"
                    "Retrieved context (hierarchical-memory entries, if present, are not independently verified):\n" + context
                )
                return Answer(
                    question=question,
                    mode=mode_spec.name.value,
                    answer=answer_text,
                    subject=subject,
                    evidence=[],
                    truth_status="UNKNOWN",
                    sources=sources,
                    classical=True,
                )
            return Answer(
                question=question,
                mode=mode_spec.name.value,
                answer=(
                    "No expert rule matched and no LLM provider is available in this mode. "
                    "Import documents into the Archive or select RESEARCH, AUDIT, or HYBRID "
                    "to enable an explicitly permitted provider."
                ),
                subject=subject,
                evidence=[],
                truth_status="UNKNOWN",
                sources=sources,
                classical=True,
            )

        system = build_system(mode_spec)
        user = build_user_message(question, context=context, subject=subject)
        raw = provider.complete(system, user)

        truth = reconcile(raw)
        clean = strip_status_line(raw)
        evidence = extract_evidence(raw)

        return Answer(
            question=question,
            mode=mode_spec.name.value,
            answer=clean,
            subject=subject,
            evidence=evidence,
            truth_status=truth,
            sources=sources,
            classical=False,
        )
