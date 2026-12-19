"""The strategy step (FR-BB-02). Lane B."""
import re

from ..models import AddItem, Change, Core, Finding, Item, SetValue
from .contracts import Check, StrategyDraft

ONE_SENTENCE = "one-sentence-position"
KEEP_PROMISE = "keep-the-promise"
JUDGE = (ONE_SENTENCE, KEEP_PROMISE)  # who and why (ai); whether the promise can be kept (a person)

DRAFT_KEYS = ("audience", "positioning", "promise", "proof")
PROOF_REASON = "What shows the promise is kept"

# A full stop after one of these does not end a sentence.
_ABBREVIATIONS = {"e.g.", "i.e.", "etc.", "vs.", "mr.", "mrs.", "ms.", "dr.", "st.", "inc.", "ltd.", "co.", "no."}
_BREAK = re.compile(r"(?<=[.!?])\s+|\s*\n\s*")


def check_strategy(draft: StrategyDraft) -> Check:
    """Positioning is one sentence naming who and why (rule one-sentence-position); the promise names something
    provable (keep-the-promise, judged by a person). Returns the ai and human rule ids to judge (FR-BB-02).

    Code can count sentences and see whether proof was given; whether the sentence names who and why, and whether
    the promise can be kept, stay in `judge`."""
    findings = []
    if (count := len(sentences(draft.positioning))) > 1:
        findings.append(Finding(severity="error", rule=ONE_SENTENCE,
                                message=f"The positioning has {count} sentences. Say who it is for and why to choose it "
                                        "in one."))
    if draft.proof is None:
        findings.append(Finding(severity="warning", rule=KEEP_PROMISE,
                                message="No proof is given. Say what shows the promise is kept, or a person cannot "
                                        "judge it."))
    return Check(passed=not any(f.severity == "error" for f in findings), findings=findings, judge=list(JUDGE))


def sentences(text: str) -> list[str]:
    """The sentences in text: a break after . ! or ? followed by a space, or at a line end; a known abbreviation
    such as 'e.g.' does not end one."""
    found: list[str] = []
    for part in (p for p in _BREAK.split(text.strip()) if p):
        if found and found[-1].split()[-1].casefold() in _ABBREVIATIONS:
            found[-1] = f"{found[-1]} {part}"
        else:
            found.append(part)
    return found


def strategy_changes(core: Core, draft: StrategyDraft) -> list[Change]:
    """The change list that records the draft: a set per strategy key that differs (FR-BB-02, FR-BB-09). Proof, when
    given, is stored as strategy.proof: set when the brand has it, added (flexible) when it does not."""
    changes: list[Change] = []
    answers = draft.model_dump()
    for key in DRAFT_KEYS:
        value = answers[key]
        if value is None:
            continue
        if key in core.strategy:
            if core.strategy[key].value != value:
                changes.append(SetValue(op="set", path=f"strategy.{key}", value=value))
        else:
            changes.append(AddItem(op="add", path=f"strategy.{key}",
                                   item=Item(value=value, status="flexible", reason=PROOF_REASON)))
    return changes
