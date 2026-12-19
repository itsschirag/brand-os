"""Builds a design review: code findings, the rules left to judge, and approved work to compare against.

Brand OS does not look at the design itself and gives no score. The agent judges what code cannot,
by comparing the work with approved references, and a person makes the decision.
"""
import re
from typing import Any

from .checks import check_design, check_pattern
from .models import DesignPair, Pattern
from .store import BrandError, Store

SLUG = re.compile(r"[a-z][a-z0-9_-]{0,79}")
SIZE = re.compile(r"[0-9]{1,5}x[0-9]{1,5}")
REVIEW_STAGES = {"express", "launch"}  # used when no stage is given: work that is being made or shipped
SEVERITY = {"must_pass": "error", "scored": "warning", "advisory": "note"}

HOW_TO_REPORT = [
    "Look at the work itself (a screenshot or the file) and form your own view before reading anyone else's review.",
    "Open every approved reference and compare the work with it side by side: say what it shares and where it departs. "
    "Do the same with the discouraged ones and say if the work repeats their mistakes.",
    "Departing in a 'free' area is fine. Departing from a 'must' or repeating an 'avoid' is a finding.",
    "Judge each rule in judge_now. For each problem give: severity (error for must_pass, warning for scored, "
    "note for advisory), the rule id or reference it rests on, what you saw, a suggested fix, and your confidence "
    "(low, medium or high).",
    "Give no overall score. Group findings by severity and keep any point where reviewers disagree.",
    "Work that takes a new direction but breaks no 'must' and no must_pass rule is not an error: "
    "say so, and flag it for a person as a possible new pattern.",
    "List the for_people rules as not checked (the 'first' ones by name), together with not_checked.",
    "A person decides whether to approve, ask for changes or reject. You only recommend.",
]


def _reference(store: Store, brand: str, ref) -> dict[str, Any]:
    if ref.ref.startswith(("http://", "https://")):
        return {"ref": ref.ref, "note": ref.note, "link": True}
    if "://" in ref.ref:  # file:// and other schemes could point anywhere on the machine
        return {"ref": ref.ref, "note": ref.note, "found": False, "problem": "only http(s) links or paths in the brand folder"}
    folder = store.folder(brand).resolve()
    path = (folder / ref.ref).resolve()
    if not path.is_relative_to(folder):  # never point an agent at a file outside the brand folder
        return {"ref": ref.ref, "note": ref.note, "found": False, "problem": "outside the brand folder"}
    return {"ref": ref.ref, "note": ref.note, "path": str(path), "found": path.is_file()}


def _pattern(store: Store, brand: str, pattern: Pattern) -> dict[str, Any]:
    """The pattern with its references found. A sub-brand's inherited pattern points into the parent's folder."""
    brand = store.pattern_owner(brand, pattern.id)
    data = pattern.model_dump(exclude={"approved", "discouraged"})
    data["approved"] = [_reference(store, brand, r) for r in pattern.approved]
    data["discouraged"] = [_reference(store, brand, r) for r in pattern.discouraged]
    return data


def review(store: Store, brand: str, pattern: str | None = None, colors: list[str] = (), pairs: list[DesignPair] = (),
           fonts: list[str] = (), size: str | None = None, engine: str | None = None, stage: str | None = None) -> dict[str, Any]:
    """The review of one brand's work. Every read in it sees the same folders: discovery runs once (ADR-003)."""
    with store.pinned():
        return _review(store, brand, pattern, colors, pairs, fonts, size, engine, stage)


def _review(store: Store, brand: str, pattern: str | None, colors, pairs, fonts, size: str | None, engine: str | None,
            stage: str | None) -> dict[str, Any]:
    # Agent-supplied text that is echoed back is checked first, so it cannot carry instructions or hidden characters.
    if pattern is not None and not SLUG.fullmatch(pattern):
        raise BrandError("pattern must be a pattern id: lower case letters, digits, - and _, at most 80 characters")
    if size is not None:
        size = size.replace(" ", "").lower()
        if not SIZE.fullmatch(size):
            raise BrandError("size must be width x height in pixels, such as 1080x1080")
    core, patterns = store.core(brand), store.patterns(brand)
    chosen = None
    if pattern:
        if not patterns:
            raise BrandError(f"brand '{brand}' has no patterns.yaml; review without a pattern")
        chosen = next((p for p in patterns.patterns if p.id == pattern), None)
        if not chosen:
            raise BrandError(f"no pattern '{pattern}'; available: {', '.join(p.id for p in patterns.patterns)}")
    engine = engine or (chosen.engine if chosen else None)

    colors, pairs, fonts = list(colors), list(pairs), list(fonts)
    config = store.config  # one settings object for every check in this review (ADR-005)
    findings = check_design(core, store.retired_colors(brand), colors, pairs, fonts, config)
    if chosen:
        findings += check_pattern(core, chosen, colors, pairs, fonts, size, config)

    named = set(chosen.rules) if chosen else set()
    rules = [r for r in store.rules(stage, engine)
             if r.id in named or stage or REVIEW_STAGES & set(r.stages)]
    rules += [r for r in store.rules() if r.id in named and r not in rules]
    judge_now = [{"id": r.id, "level": r.level, "rule": r.rule, "check": r.check, "why": r.why, "pattern_rule": r.id in named}
                 for r in rules if r.judge == "ai"]
    human = [r for r in rules if r.judge == "human"]
    for_people = {  # must-pass and pattern rules in full; the rest by id, to keep the review readable
        "first": [{"id": r.id, "level": r.level, "check": r.check} for r in human if r.level == "must_pass" or r.id in named],
        "also": [r.id for r in human if r.level != "must_pass" and r.id not in named],
    }

    not_checked = ["anything in the work itself: Brand OS did not see it"]
    if not (colors or pairs or fonts):
        not_checked.insert(0, "colors, pairs and fonts: none were read back from the design, so they were not checked")
    if not chosen:
        not_checked.append("pattern fit: no pattern was named")
    if size and not (chosen and chosen.sizes):
        not_checked.append(f"size {size}: " + ("the pattern lists no sizes" if chosen else "no pattern was named to check it against"))

    out: dict[str, Any] = {
        "brand": brand,
        "version": core.version,
        "lineage": [ref.model_dump() for ref in store.lineage(brand)],  # child first (FR-P0-10)
        "patterns_version": patterns.version if patterns else None,
        "passed_code_checks": not any(f.severity == "error" for f in findings),
        "code_findings": [f.model_dump() for f in findings],
        "pattern": _pattern(store, brand, chosen) if chosen else None,
        "judge_now": judge_now,
        "for_people": for_people,
        "not_checked": not_checked,
        "how_to_report": HOW_TO_REPORT,
    }
    if not chosen and patterns:
        out["patterns_to_consider"] = [{"id": p.id, "name": p.name, "tasks": p.tasks, "channels": p.channels}
                                       for p in patterns.patterns if not engine or p.engine == engine]
    return out
