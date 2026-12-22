"""Builds a design review: code findings, the rules left to judge, and approved work to compare against.

Brand OS does not look at the design itself and gives no score (BR-P2-03). The agent judges what code cannot,
by comparing the work with approved references, and a person makes the decision.

A review inside a project (Phase 2) also sees the project's own patterns, applies the project's exceptions, lists
earlier approved and rejected work from the brand's memory, and carries the basis it was made against. Without a
project the output is exactly what it was before Phase 2.
"""
import re
from pathlib import Path
from typing import Any

from .checks import check_design, check_pattern
from .layout import PROJECTS
from .models import Core, DesignPair, Finding, Pattern, Patterns
from .projects import exceptions, policy, references
from .projects.contracts import Picked, SourcedPattern
from .projects.patterns import merge_patterns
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


def _reference(folder: Path, ref, where: str = "brand", within: Path | None = None) -> dict[str, Any]:
    """A pattern's reference, found in `folder` (the holding brand's, or a project's inside `within`, its brand's)."""
    if ref.ref.startswith(("http://", "https://")):
        return {"ref": ref.ref, "note": ref.note, "link": True}
    if "://" in ref.ref:  # file:// and other schemes could point anywhere on the machine
        return {"ref": ref.ref, "note": ref.note, "found": False, "problem": f"only http(s) links or paths in the {where} folder"}
    folder = folder.resolve()
    path = (folder / ref.ref).resolve()
    # never point an agent at a file outside the folder, nor through a project folder linked out of its brand
    if not path.is_relative_to(folder) or (within is not None and not path.is_relative_to(within.resolve())):
        return {"ref": ref.ref, "note": ref.note, "found": False, "problem": f"outside the {where} folder"}
    return {"ref": ref.ref, "note": ref.note, "path": str(path), "found": path.is_file()}


def _pattern(store: Store, brand: str, pattern: Pattern, sourced: list[SourcedPattern] | None = None) -> dict[str, Any]:
    """The pattern with its references found. A sub-brand's inherited pattern points into the parent's folder; in a
    project review the pattern also says where it comes from, and a project's own points into the project's folder."""
    if sourced is None:
        folder, where, within = store.folder(store.pattern_owner(brand, pattern.id)), "brand", None
    else:
        found = next(s for s in sourced if s.pattern.id == pattern.id)
        if found.source == "project":
            within = store.folder(brand)
            folder, where = within / PROJECTS / found.holder, "project"
        else:
            folder, where, within = store.folder(found.holder), "brand", None
    data = pattern.model_dump(exclude={"approved", "discouraged"})
    data["approved"] = [_reference(folder, r, where, within) for r in pattern.approved]
    data["discouraged"] = [_reference(folder, r, where, within) for r in pattern.discouraged]
    if sourced is not None:
        data["source"], data["holder"] = found.source, found.holder
    return data


def review(store: Store, brand: str, pattern: str | None = None, colors: list[str] = (), pairs: list[DesignPair] = (),
           fonts: list[str] = (), size: str | None = None, engine: str | None = None, stage: str | None = None,
           project: str | None = None, person: str | None = None) -> dict[str, Any]:
    """The review of one brand's work. Every read in it sees the same folders: discovery runs once (ADR-003).

    With `project` (FR-P2-03, FR-P2-07, FR-P2-16, FR-P2-18) the review sees the brand's patterns plus the project's
    own, each with its source; applies the project's exceptions; lists earlier work from the brand's memory, within
    what `person` may see (BR-P2-07); and adds `project`, `basis`, `references`, `discouraged`, `references_withheld`,
    `expired_exceptions` and `exceptions_not_applied`. `person` is only read with a project. Without a project the
    output is exactly what it was before Phase 2."""
    with store.pinned():
        return _review(store, brand, pattern, colors, pairs, fonts, size, engine, stage, project, person)


def _review(store: Store, brand: str, pattern: str | None, colors, pairs, fonts, size: str | None, engine: str | None,
            stage: str | None, project: str | None = None, person: str | None = None) -> dict[str, Any]:
    # Agent-supplied text that is echoed back is checked first, so it cannot carry instructions or hidden characters.
    if pattern is not None and not SLUG.fullmatch(pattern):
        raise BrandError("pattern must be a pattern id: lower case letters, digits, - and _, at most 80 characters")
    if size is not None:
        size = size.replace(" ", "").lower()
        if not SIZE.fullmatch(size):
            raise BrandError("size must be width x height in pixels, such as 1080x1080")
    _check_project_args(project, person)
    if person is not None:
        _may_see(store, brand, project, person)
    core, patterns = store.core(brand), store.patterns(brand)
    sourced = _sourced(store, brand, core, patterns, project) if project is not None else None
    choices = [s.pattern for s in sourced] if sourced is not None else patterns.patterns if patterns else None
    chosen = None
    if pattern:
        if choices is None:
            raise BrandError(f"brand '{brand}' has no patterns.yaml; review without a pattern")
        chosen = next((p for p in choices if p.id == pattern), None)
        if not chosen and patterns is None and not choices:  # only in a project: the brand and the project have none
            raise BrandError(f"brand '{brand}' has no patterns.yaml; review without a pattern")
        if not chosen:
            raise BrandError(f"no pattern '{pattern}'; available: {', '.join(p.id for p in choices)}")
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
        "pattern": _pattern(store, brand, chosen, sourced) if chosen else None,
        "judge_now": judge_now,
        "for_people": for_people,
        "not_checked": not_checked,
        "how_to_report": HOW_TO_REPORT,
    }
    if not chosen and choices is not None:
        out["patterns_to_consider"] = [{"id": p.id, "name": p.name, "tasks": p.tasks, "channels": p.channels}
                                       for p in choices if not engine or p.engine == engine]
    if project is not None:
        _in_project(store, brand, project, person, out, findings, chosen, sourced)
    return out


def _check_project_args(project: str | None, person: str | None) -> None:
    if project is not None and not SLUG.fullmatch(project):
        raise BrandError("project must be a project id: lower case letters, digits, - and _, at most 80 characters")
    if person is not None:
        if project is None:
            raise BrandError("person limits the references of a review inside a project; name the project too")
        if not SLUG.fullmatch(person):
            raise BrandError("person must be a person id: lower case letters, digits, - and _, at most 80 characters")


def _may_see(store: Store, brand: str, project: str, person: str) -> None:
    """BR-P2-07, FR-P2-16: a person reviews only inside a project they may see. Checked before any pattern, exception
    or memory is read, and the refusal names nothing but what the caller gave, so no pattern, reason or other
    person's or project's name leaks through it."""
    company = store.company()   # a broken company.yaml raises its own error here
    if company is not None and not any(p.id == person for p in company.people):
        raise BrandError(f"'{person}' is not a person in company.yaml")   # policy.person_of would list everyone
    if project not in policy.visible_projects(company, person, brand, [project]):
        raise BrandError(f"'{person}' may not see project '{project}'")


def _sourced(store: Store, brand: str, core: Core, patterns: Patterns | None, project: str) -> list[SourcedPattern]:
    """The patterns a project sees, each with its source: the brand chain's, then the project's own. merge_patterns
    refuses a project pattern with a brand pattern's id (FR-P2-03, BR-P2-04)."""
    own = [SourcedPattern(pattern=p, source="brand", holder=store.pattern_owner(brand, p.id))
           for p in (patterns.patterns if patterns else [])]
    rule_ids = {r.id for r in store.rules()} | set(store.config.rules.off)  # as for the brand: a pattern may name an off rule
    return merge_patterns(own, store.project_patterns(brand, project), project, core, rule_ids)


def _in_project(store: Store, brand: str, project: str, person: str | None, out: dict[str, Any], findings: list[Finding],
                chosen: Pattern | None, sourced: list[SourcedPattern]) -> None:
    """Add what a review inside a project carries (FR-P2-07, FR-P2-16, FR-P2-18, ADR-018 to ADR-020)."""
    source = {s.pattern.id: s.source for s in sourced}
    for item in out.get("patterns_to_consider", []):
        item["source"] = source[item["id"]]
    company = store.company()
    applied = exceptions.apply_exceptions(findings, store.exception_log(brand, project), chosen.id if chosen else None,
                                          store.today(), store.rules(), sourced)
    # the brand's own memory only: a sub-brand never lists its parent's work (ADR-019). // OQ-P2-07 assumption
    picked = (references.pick_references(store.memory(brand), brand, project, chosen.id, source[chosen.id], company, person)
              if chosen else Picked(approved=[], discouraged=[], withheld=[]))
    out.update({
        "project": project,
        "basis": store.basis(brand, project).model_dump(),
        "passed_code_checks": not any(f.severity == "error" for f in applied.findings),
        "code_findings": [f.model_dump() for f in applied.findings],
        "expired_exceptions": applied.expired,
        "exceptions_not_applied": applied.not_applied,
        "references": [r.model_dump() for r in picked.approved],
        "discouraged": [r.model_dump() for r in picked.discouraged],
        "references_withheld": picked.withheld,
    })
