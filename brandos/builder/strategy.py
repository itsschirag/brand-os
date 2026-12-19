"""The strategy step (FR-BB-02). Lane B."""
import re

from ..models import AddItem, Change, Core, Finding, Item, SetValue
from .contracts import Check, StrategyDraft

ONE_SENTENCE = "one-sentence-position"
KEEP_PROMISE = "keep-the-promise"
JUDGE = (ONE_SENTENCE, KEEP_PROMISE)  # who and why (ai); whether the promise can be kept (a person)

DRAFT_KEYS = ("audience", "positioning", "promise", "proof")
PROOF_REASON = "What shows the promise is kept"

# Work only a person can do on every strategy draft (BR-BB-03): code cannot tell whether a promise is kept.
PERSON_PROMISE = "A person must confirm the promise is kept today and the proof is true before it is approved."

# A full stop after one of these ends a sentence only when a capitalised word follows, and even then maybe not
# ('Acme Inc. Makes lamps' or 'Dr. Smith'): such a break is a warning, never an error.
_ABBREVIATIONS = {"u.s.", "u.k.", "e.g.", "i.e.", "etc.", "inc.", "ltd.", "co.", "dr.", "st.", "mr.", "mrs.", "ms.",
                  "vs.", "no."}
_CJK_ENDS = "\u3002\uff01\uff1f"  # 。！？ end a sentence with no space after them
_END = re.compile(r"(?P<end>\.{2,}|\u2026|[.!?\u3002\uff01\uff1f]+)(?P<close>[\"'\u201d\u2019\u00bb)\]}\u300d\u300f]*)(?P<space>\s*)")
_OPENERS = "\"'\u201c\u2018\u00ab([{\u300c\u300e"


def check_strategy(draft: StrategyDraft) -> Check:
    """Positioning is one sentence naming who and why (rule one-sentence-position); the promise names something
    provable (keep-the-promise, judged by a person). Returns the ai and human rule ids to judge (FR-BB-02).

    Code can count sentences and see whether proof was given; whether the sentence names who and why stays in
    `judge`, and whether the promise is kept is always in `person` (BR-BB-03). A sure second sentence is an error;
    a break that hangs on an abbreviation is only a warning."""
    findings = []
    sure, maybe = sentence_breaks(draft.positioning)
    if sure:
        findings.append(Finding(severity="error", rule=ONE_SENTENCE,
                                message=f"The positioning has {sure + 1} sentences. Say who it is for and why to choose "
                                        "it in one."))
    elif maybe:
        findings.append(Finding(severity="warning", rule=ONE_SENTENCE,
                                message="The positioning may have more than one sentence: an abbreviation is followed "
                                        "by a capital letter. Check it reads as one sentence."))
    if draft.proof is None:
        findings.append(Finding(severity="warning", rule=KEEP_PROMISE,
                                message="No proof is given. Say what shows the promise is kept, or a person cannot "
                                        "judge it."))
    return Check(passed=not any(f.severity == "error" for f in findings), findings=findings, judge=list(JUDGE),
                 person=[PERSON_PROMISE])


def sentence_breaks(text: str) -> tuple[int, int]:
    """Sentence breaks inside text: (sure, maybe). A line break is a sure break. Within a line, a break follows
    . ! ? ... or the ellipsis, after any closing quotes or brackets, when more text follows: always for 。！？; for
    an ellipsis only before a capital; with no space only between two words of two letters or more before a
    capital (so 'U.S.A', 'Ph.D.' and '2.5' do not break); after a listed abbreviation or one-letter initial, a
    maybe before a capital and nothing before a lower-case word; and before any other lower-case word at most a
    maybe, since 'approx. ten' and 'the Yahoo! crowd' are one sentence (audit F3)."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sure, maybe = max(len(lines) - 1, 0), 0
    for line in lines:
        for m in _END.finditer(line):
            rest = line[m.end():]
            if not rest:
                continue
            kind = _break_kind(line[:m.start()], m, rest)
            sure += kind == "sure"
            maybe += kind == "maybe"
    return sure, maybe


def _break_kind(before: str, m: re.Match, rest: str) -> str | None:
    end = m["end"]
    if any(ch in _CJK_ENDS for ch in end):
        return "sure"
    word = before.split()[-1] if before.split() else ""
    following = rest.lstrip(_OPENERS)
    capital, lower = following[:1].isupper(), following[:1].islower()
    if not m["space"]:  # 'roasters.The' or 'U.S.A' or '2.5'
        if m["close"] or not capital:
            return "sure" if m["close"] and capital else None
        if f"{word}{end}".casefold() in _ABBREVIATIONS:
            return "maybe"
        next_word = re.match(r"[^\W\d_]*", following).group()
        return "sure" if len(word) >= 2 and word[-1].isalpha() and "." not in word and len(next_word) >= 2 else None
    if end in ("\u2026",) or end.startswith(".."):
        return "sure" if capital else None
    if end == "." and (f"{word}.".casefold() in _ABBREVIATIONS or (len(word) == 1 and word.isalpha())):
        return "maybe" if capital else None
    return "maybe" if lower else "sure"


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
