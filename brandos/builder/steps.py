"""Builder step status (FR-BB-01). Lane B. The dialogues are program data read by Store.builder_dialogue."""
from ..models import (
    REQUIRED_LOGO_KINDS,
    STEP_ORDER,
    AnyProposal,
    ChangeSet,
    Core,
    Decision,
    Logo,
    Patterns,
    Rival,
)
from .contracts import STEP_PATHS, StepState, Steps

VALUE_STEPS = tuple(s for s, paths in STEP_PATHS.items() if paths)  # steps whose choices live in core.yaml

NAME_STEP = "name"
NOTE_WAITING = "A change is waiting for a person to approve it."
NOTE_NO_RIVALS = "No rival records yet: a person adds them with brandos rival add."
NOTE_NO_LOGO = "No logo yet: a person adds versions with brandos logo add."
NOTE_NO_PATTERNS = "No patterns yet: a person starts them with brandos patterns start."


def builder_steps(core: Core, template: Core, proposals: list[AnyProposal], decisions: list[Decision],
                  rivals: list[Rival], logo: Logo | None, patterns: Patterns | None) -> Steps:
    """Every step in STEP_ORDER with its status and the next step (FR-BB-01).

    approved: an approved decision (single path or change set) touches one of the step's STEP_PATHS, or the step's
    values differ from the sample `template`. proposed: an open proposal touches the step's paths. The name step is
    approved whenever no open proposal touches `name`, and proposed while one does: every brand's name was set by a
    person, at `brandos init` or `brandos brand new`, or by the template's own author (CEO decision F2, lane B
    re-audit; reverses CR-7 Amendment 1's decision-only rule). rivals also needs a rival
    record; logo comes from the logo record (every required kind and both sizes), patterns from patterns.yaml
    holding patterns, and book from every step before it being approved. Otherwise not_started.

    A rollback undoes the approvals made after the version it restores. An approved step with an open proposal
    stays approved and lists the proposal: its approved value holds until a person decides."""
    decided = _approved_steps(decisions)
    states: list[StepState] = []
    for step in STEP_ORDER:
        if step in VALUE_STEPS:
            states.append(_value_step(step, core, template, proposals, decided, rivals))
        elif step == "logo":
            states.append(_logo_step(logo))
        elif step == "patterns":
            has = patterns is not None and bool(patterns.patterns)
            states.append(StepState(step=step, status="approved" if has else "not_started",
                                    note=None if has else NOTE_NO_PATTERNS))
        else:  # book: an output, ready once every step before it is approved
            waiting = [s.step for s in states if s.status != "approved"]
            states.append(StepState(step=step, status="not_started" if waiting else "approved",
                                    note=f"Needs approved: {', '.join(waiting)}." if waiting else None))
    return Steps(steps=states, next=next((s.step for s in states if s.status != "approved"), None))


def _value_step(step: str, core: Core, template: Core, proposals: list[AnyProposal], decided: set[str],
                rivals: list[Rival]) -> StepState:
    open_ids = [p.id for p in proposals if p.status == "open" and any(_touches(step, path) for path in _paths(p))]
    if step == NAME_STEP:
        return StepState(step=step, status="proposed" if open_ids else "approved", proposals=open_ids)
    approved = step in decided or _differs(step, core, template)
    if step == "rivals" and not rivals:  # the competitors list alone is not the rivals step
        return StepState(step=step, status="proposed" if open_ids else "not_started", proposals=open_ids,
                         note=NOTE_NO_RIVALS)
    if approved:
        return StepState(step=step, status="approved", proposals=open_ids, note=NOTE_WAITING if open_ids else None)
    return StepState(step=step, status="proposed" if open_ids else "not_started", proposals=open_ids)


def _logo_step(logo: Logo | None) -> StepState:
    if logo is None:
        return StepState(step="logo", status="not_started", note=NOTE_NO_LOGO)
    missing = [f"a {kind} version" for kind in REQUIRED_LOGO_KINDS if kind not in {v.kind for v in logo.versions}]
    missing += [what for what, value in (("the minimum size", logo.min_size_px), ("the clear space", logo.clear_space))
                if value is None]
    if missing:
        return StepState(step="logo", status="not_started", note=f"Missing: {', '.join(missing)}.")
    return StepState(step="logo", status="approved")


def _approved_steps(decisions: list[Decision]) -> set[str]:
    """Steps with an approval in effect: approvals add steps; a rollback to version V restores the steps that were
    in effect at V (none for a version reached before any approval); rejections change nothing."""
    current: set[str] = set()
    at_version: dict[str, set[str]] = {}
    for d in decisions:
        if d.outcome == "approved":
            current = current | {s for s in VALUE_STEPS if any(_touches(s, path) for path in _paths(d))}
        elif d.outcome == "rolled_back":
            current = set(at_version.get(d.new_value, set()))
        at_version[d.version] = current
    return current


def _paths(record: AnyProposal | Decision) -> list[str]:
    """The core paths a proposal or decision changes: its changes' paths for a change set, else its one path."""
    changes = record.changes if isinstance(record, ChangeSet | Decision) else None
    return [c.path for c in changes] if changes else [record.path]


def _touches(step: str, path: str) -> bool:
    return any(path.startswith(p) if p.endswith(".") else path == p for p in STEP_PATHS[step])


def _differs(step: str, core: Core, template: Core) -> bool:
    """True when the brand's values for the step differ from the template's. Items compare by value (and role for
    colours), not by status or reason."""
    mine, theirs = core.model_dump(), template.model_dump()
    return any(_values(mine[path.rstrip(".")]) != _values(theirs[path.rstrip(".")]) for path in STEP_PATHS[step])


def _values(dumped: dict | list | str) -> dict | list | str:
    """A dumped section without each item's status and reason; a list (pairs, competitors) or the name as it is."""
    if not isinstance(dumped, dict):
        return dumped
    return {key: {k: v for k, v in item.items() if k not in ("status", "reason")} for key, item in dumped.items()}
