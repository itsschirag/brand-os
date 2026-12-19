"""The strategy step (FR-BB-02). Lane B."""
from ..models import Change, Core
from .contracts import Check, StrategyDraft


def check_strategy(draft: StrategyDraft) -> Check:
    """Positioning is one sentence naming who and why (rule one-sentence-position); the promise names something
    provable (keep-the-promise, judged by a person). Returns the ai and human rule ids to judge (FR-BB-02)."""
    raise NotImplementedError("lane B: FR-BB-02")


def strategy_changes(core: Core, draft: StrategyDraft) -> list[Change]:
    """The change list that records the draft: a set per strategy key that differs (FR-BB-02, FR-BB-09)."""
    raise NotImplementedError("lane B: FR-BB-02")
