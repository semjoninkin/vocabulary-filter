# SPDX-License-Identifier: CC0-1.0
"""Strategy pattern for the passes of the dharma filter.

Input: the pass definitions of passes.yaml, the hits of a word report, and a
pass context with the rules, the model registry, a scorer factory, and the
verdicts.
Output: the hits with the recorded outcomes of the passes that ran, and the
hits that the verification pass moved out of the candidate list.
Pass is the common interface. Each kind has one implementation, and KINDS
maps kinds to implementations. The same kind may be declared more than once
under distinct names. The run order comes only from the order
numbers in passes.yaml.
Depends on definitions, rules, passes, and verdicts.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .definitions import PassDefinition
from .passes import model_entries, record_model_passes
from .rules import Rule, record_cleanup
from .verdicts import Verdict, matching_verdict

CLEANUP_AFTER = "cleanup_after"


@dataclass
class PassContext:
    """Data shared by the passes of one run."""

    rules: list[Rule] = field(default_factory=list)
    models: list[dict[str, Any]] = field(default_factory=list)
    scorer_factory: Callable[..., Any] | None = None
    run_model_passes: bool = False
    verdicts: list[Verdict] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)


class Pass(ABC):
    """Common interface of every pass."""

    def __init__(self, definition: PassDefinition) -> None:
        self.definition = definition

    @abstractmethod
    def apply(self, hits: list[dict[str, Any]], context: PassContext) -> None:
        """Apply this pass to the hits in report mode."""


class LexicalPass(Pass):
    """Lexical matching against words.yaml.

    The hits are produced by the word matching in the report builder, so this
    pass records nothing further.
    """

    def apply(self, hits: list[dict[str, Any]], context: PassContext) -> None:
        return None


class DictionaryPass(Pass):
    """Dictionary scoring with the external dictionaries.

    The scoring runs as the separate command filter/score_dictionaries.py and
    writes separate output files, so this pass does not change the word report.
    """

    def apply(self, hits: list[dict[str, Any]], context: PassContext) -> None:
        return None


class ModelPass(Pass):
    """Model passes, one sub-pass per selected model of this pass."""

    def apply(self, hits: list[dict[str, Any]], context: PassContext) -> None:
        if not context.run_model_passes:
            return None
        if context.scorer_factory is None:
            raise ValueError("model passes require a scorer factory")
        entries = model_entries(context.models, self.definition.name)
        record_model_passes(hits, entries, context.scorer_factory)
        return None


class CleanupPass(Pass):
    """Cleanup with the deterministic rules of rules.yaml.

    The outcome is recorded on the hit under the name of this pass, so two
    cleanup passes keep distinct outcomes.
    """

    def apply(self, hits: list[dict[str, Any]], context: PassContext) -> None:
        record_cleanup(hits, context.rules, self.definition.name)
        return None


class VerificationPass(Pass):
    """Final verification: false positives move from hits to rejected.

    A hit is a false positive when its verdict is false_positive, or when the
    cleanup_after pass decided allow and no verdict confirms the hit. A deny
    decision is not a false positive. A hit with a confirmed verdict stays and
    is marked verified. The statuses of the remaining hits do not change.
    """

    def apply(self, hits: list[dict[str, Any]], context: PassContext) -> None:
        kept: list[dict[str, Any]] = []
        for hit in hits:
            verdict = matching_verdict(hit, context.verdicts)
            after = hit.get(CLEANUP_AFTER)
            rejection: dict[str, Any] | None = None
            if verdict is not None and verdict.verdict == "false_positive":
                rejection = {
                    "by": "verdict",
                    "reason": verdict.reason,
                    "source": verdict.source,
                }
            elif (
                verdict is None or verdict.verdict != "confirmed"
            ) and after is not None and after["decision"] == "allow":
                rejection = {
                    "by": CLEANUP_AFTER,
                    "reason": "explicit allow decision of the cleanup_after pass",
                    "rules": list(after["rules"]),
                }
            if rejection is not None:
                moved = dict(hit)
                moved["rejection"] = rejection
                context.rejected.append(moved)
                continue
            if verdict is not None and verdict.verdict == "confirmed":
                hit["verified"] = True
            kept.append(hit)
        hits[:] = kept
        return None


class PlaceholderPass(Pass):
    """A pass declared with status placeholder. It does nothing."""

    def apply(self, hits: list[dict[str, Any]], context: PassContext) -> None:
        return None


KINDS: dict[str, type[Pass]] = {
    "lexical": LexicalPass,
    "dictionary": DictionaryPass,
    "model": ModelPass,
    "cleanup": CleanupPass,
    "verification": VerificationPass,
}


def build_passes(definitions: list[PassDefinition]) -> list[Pass]:
    """Create the implementation of each definition, in definition order."""
    result: list[Pass] = []
    for definition in definitions:
        if definition.status == "placeholder":
            result.append(PlaceholderPass(definition))
            continue
        implementation = KINDS.get(definition.kind)
        if implementation is None:
            raise ValueError(f"no implementation for pass kind {definition.kind!r}")
        result.append(implementation(definition))
    return result


def run_passes(
    definitions: list[PassDefinition],
    hits: list[dict[str, Any]],
    context: PassContext,
) -> None:
    """Apply every pass to the hits, in the order of the definitions."""
    for item in build_passes(definitions):
        item.apply(hits, context)
