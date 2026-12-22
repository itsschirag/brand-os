"""What every connector returns for a brand: plain functions over a Store that build result dicts.

The MCP adapter, the CLI and any later connector call these, so a check gives one result however it is reached
(BR-P0-02, ADR-001). Connectors only parse arguments, map errors and move bytes. Nothing here imports mcp, decides
on a proposal or writes a file: brand files
are written only by store.py (BR-P2-02), and nothing here uploads or commits brand data (BR-P2-06).

Every result about one brand names the brand, the version read and its lineage, child first (FR-P0-10).

Phase 2 (projects and submissions): reads, and `submission_made`, which reaches only Store.submit and Store.revise.
Nothing here decides on a submission, withdraws one, makes or changes a project, or adds or ends an exception: those
are a person's, in their terminal (FR-P2-14, ADR-023; tests/test_p2_waist.py).
"""
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .builder import book, fonts, logo, names, palettes, rivals, starter, steps, strategy, voice
from .builder.contracts import PaletteAnswers, StrategyDraft, TypeAnswers, VoiceGuide
from .checks import check_core
from .checks import check_design as run_design_checks
from .errors import BrandError
from .models import REQUIRED_LOGO_KINDS, Core, DesignPair, Finding, SubmittedValues
from .projects import brief, checks, exceptions, patterns, policy, record, workflow
from .projects.contracts import STATES, SourcedPattern, SubmissionSummary
from .review import review
from .store import Store, errors_text

SECTIONS = ("strategy", "voice", "colors", "type", "pairs", "competitors", "art")
COMPACT_RULE_KEYS = {"id", "kind", "level", "judge", "rule", "applies_when", "conflicts_with"}
NOT_CHECKED_BY_DESIGN = "color-blind confusion, layout, imagery, wording and anything you did not pass in"


def lineage(store: Store, brand: str) -> list[dict[str, str]]:
    """The brand and each ancestor with the version read, child first."""
    return [ref.model_dump() for ref in store.lineage(brand)]


def _about(store: Store, brand: str, version: str) -> dict[str, Any]:
    return {"brand": brand, "version": version, "lineage": lineage(store, brand)}


def report(findings: list[Finding]) -> dict[str, Any]:
    return {"passed": not any(f.severity == "error" for f in findings), "findings": [f.model_dump() for f in findings]}


def brand_list(store: Store) -> dict[str, Any]:
    return {"brands": store.brands(), "folder": str(store.brands_dir)}


def brand_view(store: Store, brand: str, section: str = "all") -> dict[str, Any]:
    """The resolved brand, or one section of it, or its decisions."""
    core = store.core(brand)
    about = _about(store, brand, core.version)
    if section == "decisions":
        return {**about, "decisions": [d.model_dump(exclude_none=True) for d in store.decisions(brand)]}
    data = core.model_dump()
    if section == "all":
        return {**data, **about}
    if section not in SECTIONS:
        raise BrandError(f"unknown section '{section}'; use all, decisions or one of: {', '.join(SECTIONS)}")
    return {**about, section: data[section]}


def tokens(store: Store, brand: str) -> dict[str, Any]:
    """Approved colors and fonts as design tokens (W3C design-token shape)."""
    core = store.core(brand)
    return {
        **_about(store, brand, core.version),
        "tokens": {
            "color": {k: {"$type": "color", "$value": c.value, "$description": f"{c.role}, {c.status}"} for k, c in core.colors.items()},
            "font": {k: {"$type": "fontFamily", "$value": t.value} for k, t in core.type.items()},
        },
    }


def palette_report(store: Store, brand: str) -> dict[str, Any]:
    """The brand's own palette checked for contrast, color-blindness and closeness to competitors."""
    core = store.core(brand)
    return {**report(check_core(core, store.config)), **_about(store, brand, core.version)}


def design_pairs(pairs: Iterable[Mapping[str, Any]]) -> list[DesignPair]:
    """Validate foreground/background pairs read from a design, naming every bad one by its position."""
    checked, bad = [], []
    for i, p in enumerate(pairs):
        try:
            checked.append(DesignPair.model_validate(dict(p)))
        except ValidationError as e:
            bad.append(f"pairs[{i}] {errors_text(e)}")
    if bad:
        raise BrandError("; ".join(bad))
    return checked


def design_report(store: Store, brand: str, colors: list[str], pairs: list[DesignPair], fonts: list[str]) -> dict[str, Any]:
    """Values read from a real design checked against the brand. Colors or fonts outside the brand fail."""
    if not (colors or pairs or fonts):
        raise BrandError("nothing to check: give colors, pairs or fonts read from the design")
    core = store.core(brand)
    findings = run_design_checks(core, store.retired_colors(brand), colors, pairs, fonts, store.config)
    return {**report(findings), **_about(store, brand, core.version), "not_checked": NOT_CHECKED_BY_DESIGN}


def rules_view(store: Store, stage: str | None = None, engine: str | None = None, ids: list[str] | None = None,
               detail: bool = False) -> dict[str, Any]:
    """Switched-on rules for a stage and/or engine, compact unless ids or detail ask for the full rules."""
    rules = store.rules(stage, engine)
    if ids:
        every = store.rules()
        wanted = set(ids)
        if unknown := wanted - {r.id for r in every}:
            raise BrandError(f"unknown rule ids: {', '.join(sorted(unknown))}")
        rules = [r for r in every if r.id in wanted]
    full = bool(ids) or detail
    out = [r.model_dump(exclude_none=True, exclude_defaults=not full, include=None if full else COMPACT_RULE_KEYS) for r in rules]
    conflicts = [c.model_dump() for c in store.conflicts({r.id for r in rules})]
    return {"count": len(out), "rules": out, "conflicts": conflicts,
            **({} if full else {"more": "call get_rules with ids=[...] for check, why, evidence and sources"})}


def patterns_view(store: Store, brand: str, task: str | None = None, channel: str | None = None,
                  engine: str | None = None) -> dict[str, Any]:
    """The brand's patterns for recurring jobs, filtered by task, channel and engine."""
    found = store.patterns(brand)
    if not found:
        return {"patterns": [], "message": f"brand '{brand}' has no patterns yet; a person writes them in patterns.yaml"}
    keep = [p for p in found.patterns if (not task or task in p.tasks) and (not channel or channel in p.channels)
            and (not engine or p.engine == engine)]
    return {"version": found.version, "patterns": [p.model_dump() for p in keep],
            "available": [{"id": p.id, "tasks": p.tasks, "channels": p.channels} for p in found.patterns] if not keep else []}


def art_catalog(store: Store, kind: str = "both", group: str | None = None) -> dict[str, Any]:
    """Art mediums and styles; group filters mediums only."""
    catalog, _ = store.art()
    groups = sorted({f.group for f in catalog.mediums if f.group})
    if group and group not in groups:
        raise BrandError(f"unknown group '{group}'; use one of: {', '.join(groups)}")
    out: dict[str, Any] = {}
    if kind in ("mediums", "both"):
        out["mediums"] = [f.model_dump(exclude_defaults=True) for f in catalog.mediums if not group or f.group == group]
    if kind in ("styles", "both"):
        out["styles"] = [f.model_dump(exclude_defaults=True) for f in catalog.styles]
    return {**out, "groups": groups, "basis": "General art knowledge and our judgment."}


# --- proposals: the only writes a connector makes, and only of a proposal (BR-P0-01, BR-BB-01) -----------------

def approve_step(cli: str, brand: str, proposal_id: str) -> str:
    """What the agent tells the person: the one command that shows the proposal and asks them to type its id."""
    return f"Ask the user to review it by running, from the project folder: {cli} approve {brand} {proposal_id}"


def proposal_made(store: Store, brand: str, path: str, new_value: str, reason: str, proposed_by: str,
                  evidence: list[str], cli: str) -> dict[str, Any]:
    """A single-path proposal, saved for a person to decide (BR-BB-05: unchanged since 0.2)."""
    p = store.propose(brand, path, new_value, reason, evidence, proposed_by)
    return {**p.model_dump(exclude_none=True), "next_step": approve_step(cli, brand, p.id)}


def change_set_made(store: Store, brand: str, changes: list[Any], reason: str, proposed_by: str, evidence: list[str],
                    cli: str) -> dict[str, Any]:
    """A change set, validated whole and checked before it is saved; nothing is saved when it is refused (FR-BB-09).
    The brand does not change until a person approves the set in their terminal."""
    if not isinstance(changes, list) or not changes:
        raise BrandError("give at least one change")
    cs = store.propose_changes(brand, changes, reason, evidence, proposed_by)
    return {**cs.model_dump(exclude_none=True), **_about(store, brand, cs.base_version), "summary": cs.new_value,
            "next_step": approve_step(cli, brand, cs.id)}


def proposal_list(store: Store, brand: str) -> dict[str, Any]:
    """Open proposals, single path and change sets, as they are stored."""
    return {"proposals": [p.model_dump(exclude_none=True) for p in store.proposals(brand)]}


# --- the Brand Builder (FR-BB-01 to FR-BB-14). Every builder function is pure; these gather its inputs. -------

# How each step is done with the tools, in order (FR-BB-01, FR-BB-15). Person commands are a person's to run.
STEP_HOW = {
    "strategy": "Ask get_builder_dialogue('strategy'), check the draft with check_strategy, then propose_changes.",
    "rivals": "Ask about rivals in the strategy step. A person adds each with `brandos rival add`; then propose_changes "
              "replacing competitors with their names and lead colours.",
    "name": "Ask get_builder_dialogue('name'), check options with check_names, then propose_changes setting name. "
            "If the person keeps the name, propose nothing.",
    "voice": "Ask get_builder_dialogue('voice'), check the guide with check_voice, then propose_changes.",
    "colors": "Ask get_builder_dialogue('colors'), call suggest_palettes, offer 2 or 3, then propose_changes with the "
              "chosen palette's changes.",
    "type": "Ask get_builder_dialogue('type'), call suggest_type, offer 2 or 3 pairs, then propose_changes with the "
            "chosen pair's changes.",
    "art": "Ask get_art_dialogue, call suggest_art, offer 2 or 3 pairings, then propose_changes setting art.medium and "
           "art.style.",
    "logo": "Ask get_builder_dialogue('logo') and give the person get_logo_brief. A person adds the files with "
            "`brandos logo add` and sets sizes with `brandos logo size`; then run check_logo.",
    "patterns": "Show get_starter_patterns. A person writes them with `brandos patterns start`.",
    "book": "A person makes the brand book with `brandos book`.",
}
NO_DIALOGUE = {
    "rivals": "Rivals are asked in the strategy step; a person adds each rival with `brandos rival add`.",
    "art": "The art step uses get_art_dialogue and suggest_art.",
    "patterns": "The patterns step has no questions: show get_starter_patterns to the person.",
    "book": "The book step has no questions: a person runs `brandos book`.",
}
RIVALS_ARE_EVIDENCE = ("Rival work is evidence for comparison, never a template: do not copy a rival's name, colours "
                       "or wording (BR-BB-04).")
MOST_PALETTES = 10
MOST_NAMES = 50       # names checked in one call: a shortlist, and a bound on the work
LONGEST_NAME = 200    # characters in one name to check; a real name is far shorter


def template(store: Store) -> Core:
    """The sample every new brand starts from: a step whose values still equal it has not been started."""
    return Store(store.root, brands=store.root / "brands").core("sample")


def builder_steps_view(store: Store, brand: str) -> dict[str, Any]:
    """Every builder step with its status, the next step, and how each step is done (FR-BB-01)."""
    with store.pinned():
        core = store.core(brand)
        found = store.logo(brand)
        result = steps.builder_steps(core, template(store), store.proposals(brand, None), store.decisions(brand),
                                     store.rivals(brand), found[1] if found else None, store.patterns(brand))
        about = _about(store, brand, core.version)
    states = [{**s.model_dump(exclude_none=True), "how": STEP_HOW[s.step]} for s in result.steps]
    return {**about, "steps": states, "next": result.next}


def dialogue_view(store: Store, step: str) -> dict[str, Any]:
    """The questions for one builder step and the rules it applies (FR-BB-01)."""
    if step in NO_DIALOGUE:
        raise BrandError(NO_DIALOGUE[step])
    return {**store.builder_dialogue(step).model_dump(exclude_none=True), "how": STEP_HOW.get(step, "")}


def _changes(items: list) -> list[dict[str, Any]]:
    return [c.model_dump(exclude_none=True) for c in items]


def needs_evidence(core: Core, changes: list) -> list[str]:
    """Paths of the changes that touch a locked item: each needs evidence of its own before propose_changes accepts
    the set (// OQ-BB-04 assumption). The person's dialogue answers and date can be that evidence (// OQ-BB-09
    assumption); never invent it."""
    out = []
    for c in changes:
        section, _, key = c.path.partition(".")
        item = getattr(core, section).get(key) if key and c.op in ("set", "remove") else None
        if item is not None and item.status == "locked":
            out.append(c.path)
    return out


def _proposable(core: Core, changes: list) -> dict[str, Any]:
    return {"changes": _changes(changes), "needs_evidence": needs_evidence(core, changes)}


def _with_changes(store: Store, brand: str | None, result: dict[str, Any], make) -> dict[str, Any]:
    """With a brand: the check's result plus the change list that records it on that brand, ready for
    propose_changes. Only keys that differ from the brand are in it."""
    if brand is None:
        return result
    core = store.core(brand)
    return {**result, **_about(store, brand, core.version), **_proposable(core, make(core))}


def strategy_report(store: Store, draft: StrategyDraft, brand: str | None = None) -> dict[str, Any]:
    """A draft strategy checked (FR-BB-02). Rules in `judge` still need an ai or human judge."""
    return _with_changes(store, brand, strategy.check_strategy(draft).model_dump(),
                         lambda core: strategy.strategy_changes(core, draft))


def voice_report(store: Store, guide: VoiceGuide, brand: str | None = None) -> dict[str, Any]:
    """A voice guide checked (FR-BB-04). On a sub-brand an empty use or avoid list changes nothing (CEO D2)."""
    return _with_changes(store, brand, voice.check_voice(guide).model_dump(),
                         lambda core: voice.voice_changes(core, guide))


def names_report(store: Store, brand: str, candidates: list[str]) -> dict[str, Any]:
    """Name options checked against the house naming rules, the brand's rivals and the repo's other brand ids
    (FR-BB-03). Every name carries the checks only a person can do (BR-BB-03)."""
    if not candidates:
        raise BrandError("give at least one name to check")
    if len(candidates) > MOST_NAMES:
        raise BrandError(f"give at most {MOST_NAMES} names at a time; you gave {len(candidates)}")
    if long := [i for i, n in enumerate(candidates, 1) if len(n) > LONGEST_NAME]:
        raise BrandError(f"a name to check is at most {LONGEST_NAME} characters; name {long[0]} has {len(candidates[long[0] - 1])}")
    with store.pinned():
        core = store.core(brand)
        rival_names = list(dict.fromkeys([c.name for c in core.competitors] + [r.name for r in store.rivals(brand)]))
        # The brand's own id is left out: a name equal to it names this brand, not another one.
        others = [b for b in store.brands() if b != brand]
        report = names.check_names(candidates, rival_names, others)
        about = _about(store, brand, core.version)
    return {**about, **report.model_dump(), "checked_against": {"rivals": rival_names, "brands": others}}


def palette_suggestions(store: Store, brand: str, answers: PaletteAnswers, count: int = 3) -> dict[str, Any]:
    """Palettes that pass every check with the company's settings (FR-BB-05, BR-BB-02), each with the change list
    that makes it the brand's palette."""
    if not 1 <= count <= MOST_PALETTES:
        raise BrandError(f"count must be 1 to {MOST_PALETTES}")
    with store.pinned():
        core = store.core(brand)
        found = palettes.suggest_palettes(core, answers, store.config, count)
        about = _about(store, brand, core.version)
    out = []
    for p in found.palettes:
        entry = p.model_dump(exclude_none=True)
        try:
            entry.update(_proposable(core, palettes.palette_changes(core, p)))
        except BrandError as e:  # the brand holds a key in another role: say so rather than drop the palette
            entry.update(changes=[], needs_evidence=[], changes_problem=str(e))
        out.append(entry)
    return {**about, "palettes": out, "blocked": found.blocked}


def type_suggestions(store: Store, brand: str, answers: TypeAnswers) -> dict[str, Any]:
    """Display and body pairs from the verified font catalogue (FR-BB-06), each with the change list that records
    it. A person confirms every licence before use (BR-BB-03)."""
    with store.pinned():
        core = store.core(brand)
        found = fonts.suggest_type(core, answers, store.fonts())
        about = _about(store, brand, core.version)
    pairs = [{**p.model_dump(exclude_none=True), **_proposable(core, fonts.type_changes(core, p))} for p in found.pairs]
    return {**about, "pairs": pairs, "person": found.person}


def logo_brief_view(store: Store, brand: str) -> dict[str, Any]:
    """A Markdown brief for a designer or AI tool, from the approved core and the brand's rivals (FR-BB-07)."""
    with store.pinned():
        core = store.core(brand)
        brief = logo.logo_brief(core, store.rivals(brand))
        about = _about(store, brand, core.version)
    return {**about, "brief": brief,
            "next": "Give the brief to a designer or AI tool. A person adds each file with `brandos logo add` and sets "
                    "the sizes with `brandos logo size`; then run check_logo."}


def logo_report(store: Store, brand: str) -> dict[str, Any]:
    """The brand's logo files checked: SVG or PNG, brand colours only, the three required versions, sizes set
    (FR-BB-07). Fails closed: what cannot be checked is an error."""
    with store.pinned():
        core = store.core(brand)
        found = store.logo(brand)
        result = logo.check_logo(core, found[1] if found else None, store.logo_files(brand))
        about = _about(store, brand, core.version)
    return {**about, **result.model_dump(), "has_logo": found is not None}


def _incomplete(record, finding: Finding) -> bool:
    """A finding that says the logo is not finished yet: a required version missing, or a size not set. Matched on
    check_logo's own wording and confirmed against the record, so a colour or file error is never mistaken for one."""
    have = {v.kind for v in record.versions}
    starts = [f"no {kind} version (" for kind in REQUIRED_LOGO_KINDS if kind not in have]
    if record.min_size_px is None:
        starts.append("minimum size is not set")
    if record.clear_space is None:
        starts.append("clear space is not set")
    return finding.message.startswith(tuple(starts))


def logo_validation(store: Store, brand: str) -> dict[str, Any]:
    """The logo check as `brandos validate` reports it (CEO ruling on the lane E audit). On the brand's own logo a
    colour outside the brand, a file that cannot be read and anything that cannot be checked are errors; a missing
    version or an unset size is a warning, so a half-added logo does not fail CI. A logo inherited from a parent
    gives only warnings, each naming the parent: a sub-brand never fails validate because of its parent's logo."""
    with store.pinned():
        core = store.core(brand)
        found = store.logo(brand)
        if found is None:
            return {"has_logo": False, "inherited_from": None, "passed": True, "findings": []}
        folder, record = found
        owner = folder.parent.name
        try:
            findings = logo.check_logo(core, record, store.logo_files(brand)).findings
        except (ValueError, OSError) as e:
            findings = [Finding(severity="error", rule="use-approved-values",
                                message=f"the logo files cannot be read: {e}; a logo file is a plain SVG or PNG")]
    inherited = owner != brand
    out = []
    for f in findings:
        if inherited:
            f = f.model_copy(update={"severity": "warning", "message": f"logo inherited from {owner}: {f.message}"})
        elif f.severity == "error" and _incomplete(record, f):
            f = f.model_copy(update={"severity": "warning"})
        out.append(f)
    return {"has_logo": True, "inherited_from": owner if inherited else None,
            "passed": not any(f.severity == "error" for f in out), "findings": [f.model_dump() for f in out]}


def starter_view(store: Store, brand: str) -> dict[str, Any]:
    """A draft patterns.yaml built from the approved core, to show a person (FR-BB-08). Nothing is written."""
    with store.pinned():
        core = store.core(brand)
        draft = starter.starter_patterns(core)
        current = store.patterns(brand)
        about = _about(store, brand, core.version)
    has = current is not None and bool(current.patterns)
    return {**about, "patterns": draft.model_dump(exclude_none=True), "has_patterns": has,
            "next": "The brand already has patterns; a person edits patterns.yaml." if has else
                    "Show the draft. A person writes it with `brandos patterns start`, then edits it to fit real work."}


def rivals_view(store: Store, brand: str) -> dict[str, Any]:
    """The brand's rivals and their examples, inherited from the parent unless the brand has its own (FR-BB-12),
    and where the rival folders and core.competitors disagree (FR-BB-11)."""
    with store.pinned():
        core = store.core(brand)
        found = store.rivals(brand)
        about = _about(store, brand, core.version)
    return {**about, "rivals": [r.model_dump(exclude_none=True) for r in found],
            "warnings": rivals.rival_warnings(core, found), "note": RIVALS_ARE_EVIDENCE}


def brand_book(store: Store, brand: str) -> str:
    """The brand book as one self-contained HTML page: approved values only, pending proposals apart (FR-BB-10)."""
    with store.pinned():
        found = store.logo(brand)
        return book.book_html(store.core(brand), store.lineage(brand), store.proposals(brand), store.patterns(brand),
                              found[1] if found else None, store.logo_files(brand), store.rules())



# --- Phase 2: projects, submissions, briefs (FR-P2-02, 04, 06 to 10, 14, 20; BR-P2-07) -----------------------------
# Reads, and one write: submission_made, a submission or revision exactly as `brandos submit` makes it. Decisions,
# withdrawals, project changes and exceptions are person commands in cli.py; no function here names them.

AS_ENV = "BRANDOS_AS"     # who is looking when no --as or as_person is given (BR-P2-07)
RECORD_PROBLEM = "project-record"   # validate's finding rule for a project record that cannot be read


def looking(person: str | None = None) -> str | None:
    """The person whose recorded access limits what a read shows: the one named, else BRANDOS_AS, else nobody (every
    project). A record of access, not access control: before logins (Phase 10) anyone may name anyone (BR-P2-07)."""
    return person if person is not None else (os.environ.get(AS_ENV) or None)


def _visible(store: Store, brand: str, person: str | None) -> list[str]:
    """The brand's project ids the person may see (policy.visible_projects); every one for nobody. A name that is not
    a person is refused without listing anyone (policy.person_of would list everyone, as review._may_see avoids)."""
    company = store.company()
    if person is not None and company is not None and not any(p.id == person for p in company.people):
        raise BrandError(f"'{person}' is not a person in company.yaml")
    return policy.visible_projects(company, person, brand, store.projects(brand))


def _seen(store: Store, brand: str, person: str | None) -> set[str] | None:
    """The projects whose work the person may see in a review, or None for nobody named (every project)."""
    return None if person is None else set(_visible(store, brand, person))


def _shown_review(found: dict[str, Any], seen: set[str] | None) -> dict[str, Any]:
    """A review (stored or fresh) as the person sees it (BR-P2-07): references, discouraged work and withheld lines
    of projects they may not see are left out, so a hidden project looks the same as one that does not exist. A
    stored review lists what its submitter could see, which may be more than the reader may."""
    if seen is None:
        return found
    out = dict(found)
    for key in ("references", "discouraged"):
        if key in out:
            out[key] = [r for r in out[key] if r["project"] in seen]
    if "references_withheld" in out:   # each line is "<project>/s<n> withheld: <why>"
        out["references_withheld"] = [w for w in out["references_withheld"] if w.partition("/")[0] in seen]
    return out


def _may_see(store: Store, brand: str, project: str, person: str | None) -> None:
    """BrandError unless the person may see the project, checked before the project is read, so nothing of a hidden
    project shows in a reply. A hidden project and a missing one give the same answer."""
    if person is not None and project not in _visible(store, brand, person):
        raise BrandError(f"'{person}' may not see a project '{project}' in brand '{brand}', or there is none")


def _sourced(store: Store, brand: str, core: Core, project: str) -> list[SourcedPattern]:
    """The patterns the project sees, as review() sees them: the brand chain's with their holders, then the
    project's own; patterns.merge_patterns refuses a project pattern with a brand pattern's id (FR-P2-03)."""
    rule_ids = {r.id for r in store.rules()} | set(store.config.rules.off)
    return patterns.merge_patterns(_brand_patterns(store, brand), store.project_patterns(brand, project), project, core,
                                   rule_ids)


def _brand_patterns(store: Store, brand: str) -> list[SourcedPattern]:
    """The brand chain's patterns, each with the brand holding it."""
    found = store.patterns(brand)
    return [SourcedPattern(pattern=p, source="brand", holder=store.pattern_owner(brand, p.id))
            for p in (found.patterns if found else [])]


def _summaries(store: Store, brand: str, project: str, by: str | None = None) -> tuple[list[SubmissionSummary], list[str]]:
    """Each submission of the project as one line (FR-P2-10), and one line per submission that cannot be read.
    With `by`, only work that person made: the submission or any of its revisions."""
    out, problems = [], []
    try:
        found = store.submissions(brand, project)
    except (ValueError, OSError) as e:
        return [], [f"{project}: {e}"]
    for s in found:
        try:
            revisions = store.revisions(brand, project, s.id)
            state = workflow.state_of([r.id for r in revisions], store.submission_decisions(brand, project, s.id))
        except (ValueError, OSError) as e:
            problems.append(f"{project}/{s.id}: {e}")
            continue
        if by is not None and by not in {s.submitted_by, *(r.submitted_by for r in revisions)}:
            continue
        out.append(SubmissionSummary(project=project, id=s.id, pattern=s.pattern, submitted_by=s.submitted_by,
                                     state=state, revisions=len(revisions), created=s.created,
                                     passed_code_checks=revisions[-1].review.passed_code_checks))
    return out, problems


def decide_step(cli: str, brand: str, project: str, submission: str) -> str:
    """What the agent tells the person: the command that shows the latest revision and asks them to type its path."""
    return (f"Ask a person who may decide to run, in their own terminal in the company repo: {cli} submission "
            f"approve|request-changes|reject {brand}/{project}/{submission} --as <their id> --reason \"...\". "
            "Only a person decides; never run it yourself.")


def project_list(store: Store, brand: str, as_person: str | None = None) -> dict[str, Any]:
    """The brand's projects the person may see (FR-P2-02, BR-P2-07), each as its project.yaml holds it."""
    person = looking(as_person)
    with store.pinned():
        about = _about(store, brand, store.core(brand).version)
        shown, problems = [], []
        for project in _visible(store, brand, person):
            try:
                shown.append(store.project(brand, project).model_dump(exclude_none=True))
            except (ValueError, OSError) as e:
                problems.append(f"{project}: {e}")
    return {**about, "projects": shown, "problems": problems, "seen_as": person}


def project_view(store: Store, brand: str, project: str, as_person: str | None = None) -> dict[str, Any]:
    """One project: its record, its history, the patterns it sees with their source, its exceptions and its
    submissions (FR-P2-01 to FR-P2-03, FR-P2-10, FR-P2-17)."""
    person = looking(as_person)
    with store.pinned():
        _may_see(store, brand, project, person)
        core = store.core(brand)
        about = _about(store, brand, core.version)
        record_now = store.project(brand, project)
        history = store.project_history(brand, project)
        problems = []
        try:
            seen = [{"id": s.pattern.id, "name": s.pattern.name, "source": s.source, "holder": s.holder}
                    for s in _sourced(store, brand, core, project)]
        except (ValueError, OSError) as e:
            seen, problems = [], [f"patterns: {e}"]
        listed = exception_list(store, brand, project, person)["exceptions"]
        summaries, bad = _summaries(store, brand, project)
    return {**about, "project": record_now.model_dump(exclude_none=True),
            "history": [h.model_dump(exclude={"project"}, exclude_none=True) for h in history],
            "patterns": seen, "exceptions": listed, "submissions": [s.model_dump() for s in summaries],
            "problems": problems + bad, "seen_as": person}


def exception_list(store: Store, brand: str, project: str, as_person: str | None = None) -> dict[str, Any]:
    """The project's exceptions, each with its status today: active, expired, ended, or duplicate (a second entry
    for an id from a clone merge: only the first counts, ADR-015), and why one may not apply (FR-P2-17 to 19)."""
    person = looking(as_person)
    with store.pinned():
        _may_see(store, brand, project, person)
        core = store.core(brand)
        about = _about(store, brand, core.version)
        entries = store.exception_log(brand, project)
        active, _ = exceptions.active_exceptions(entries, store.today())
        ended = {e.exception: e for e in entries if e.kind == "end"}
        counted = {id(e) for e in exceptions.first_entries(entries)}
        try:
            sourced, rules = _sourced(store, brand, core, project), store.rules()
        except (ValueError, OSError):
            sourced, rules = None, []
        out = []
        for e in entries:
            if e.kind == "end":
                continue
            if id(e) not in counted:
                status = "duplicate"   # only the first entry for an id counts
            elif e.id in ended:
                status = "ended"
            else:
                status = "active" if any(a is e for a in active) else "expired"
            line = {**e.model_dump(exclude_none=True), "status": status}
            if e.id in ended and id(e) in counted:
                line["ended"] = ended[e.id].model_dump(exclude_none=True)
            problem = (policy.exception_problem(e, rules, sourced) if sourced is not None
                       else "the project's patterns cannot be read")
            if problem and status == "active":
                line["not_applied"] = problem
            out.append(line)
    return {**about, "project": project, "exceptions": out, "today": store.today().isoformat()}


def submission_list(store: Store, brand: str, project: str | None = None, state: str | None = None,
                    by: str | None = None, as_person: str | None = None) -> dict[str, Any]:
    """Submissions of one project or of every project the person may see, filtered by state and by who made them
    (FR-P2-10, BR-P2-07)."""
    if state is not None and state not in STATES:
        raise BrandError(f"unknown state '{state}'; states: {', '.join(STATES)}")
    person = looking(as_person)
    with store.pinned():
        about = _about(store, brand, store.core(brand).version)
        if project is not None:
            _may_see(store, brand, project, person)
            store.project(brand, project)   # a missing project is an error, not an empty list
        shown, problems = [], []
        for p in [project] if project is not None else _visible(store, brand, person):
            found, bad = _summaries(store, brand, p, by)
            shown += [s for s in found if state is None or s.state == state]
            problems += bad
    return {**about, "submissions": [s.model_dump() for s in shown], "problems": problems, "seen_as": person}


def submission_view(store: Store, brand: str, project: str, submission: str, as_person: str | None = None,
                    cli: str = "brandos") -> dict[str, Any]:
    """One submission: every revision with its files, values and stored review, every decision with its reason and
    feedback, the state, and what changed since the latest revision was reviewed (FR-P2-10, FR-P2-13)."""
    person = looking(as_person)
    with store.pinned():
        _may_see(store, brand, project, person)
        about = _about(store, brand, store.core(brand).version)
        found = store.submission(brand, project, submission)
        revisions = store.revisions(brand, project, submission)
        decisions = store.submission_decisions(brand, project, submission)
        state = workflow.state_of([r.id for r in revisions], decisions)
        paths = {r.id: {name: str(path) for name, path in store.revision_files(brand, project, submission, r.id).items()}
                 for r in revisions}
        changed = workflow.stale(revisions[-1].review.basis, store.basis(brand, project)).fields
        seen = _seen(store, brand, person)
    if state == "open":
        step = decide_step(cli, brand, project, submission)
    elif state == "changes-requested":
        step = (f"Revise it: submit_work with revise={submission}, or {cli} submit {brand}/{project} FILE... "
                f"--pattern {found.pattern} --by <id> --revise {submission}")
    else:
        step = f"{submission} is {state}; nothing more can happen to it."
    return {**about, "project": project, "submission": found.model_dump(exclude_none=True), "state": state,
            "latest": revisions[-1].id, "changed_since_review": changed,
            "revisions": [_shown_revision(r.model_dump(exclude_none=True), paths[r.id], seen) for r in revisions],
            "decisions": [d.model_dump(exclude_none=True) for d in decisions], "next_step": step}


def _shown_revision(found: dict[str, Any], paths: dict[str, str], seen: set[str] | None) -> dict[str, Any]:
    return {**found, "review": _shown_review(found["review"], seen), "paths": paths}


def _brief_inputs(store: Store, brand: str, project: str, person: str | None):
    _may_see(store, brand, project, person)
    core = store.core(brand)
    return core, store.lineage(brand), store.project(brand, project), _sourced(store, brand, core, project), store.memory(brand)


def brief_view(store: Store, brand: str, project: str, as_person: str | None = None) -> dict[str, Any]:
    """The designer brief in Markdown (FR-P2-04): goal, channels, strategy, voice, colours, fonts, art, the patterns
    the project uses, their examples and the project's approved work. Only for a person who may see the project."""
    person = looking(as_person)
    with store.pinned():
        inputs = _brief_inputs(store, brand, project, person)
        about = _about(store, brand, inputs[0].version)
    return {**about, "project": project, "brief": brief.brief_md(*inputs)}


def brief_page(store: Store, brand: str, project: str, as_person: str | None = None) -> str:
    """The same brief as one self-contained HTML page (FR-P2-04), for `brandos project brief --out`."""
    with store.pinned():
        return brief.brief_html(*_brief_inputs(store, brand, project, looking(as_person)))


def files_inside(files: list[str], folder: Path) -> list[str]:
    """The files an agent names, each as an absolute path inside `folder` (the MCP server's working folder) by
    realpath, else BrandError (// OQ-P2-12 assumption): an agent cannot copy a file from elsewhere on the machine
    into the brand repo. The path is passed on as named, not resolved, so the store still refuses a link in any
    part of it, a hard link, a FIFO and a file swapped while it is copied (ADR-016)."""
    here = folder.resolve()
    out = []
    for name in files:
        path = Path(name) if Path(name).is_absolute() else here / name
        if not path.resolve().is_relative_to(here):
            raise BrandError(f"{name} is outside the working folder {here}; submit_work copies only files in it. Move "
                             "the file in, or ask a person to run brandos submit")
        out.append(str(path))
    return out


def _values(values: Mapping[str, Any] | SubmittedValues | None) -> SubmittedValues | None:
    if values is None or isinstance(values, SubmittedValues):
        return values
    try:
        return SubmittedValues.model_validate(dict(values))
    except ValidationError as e:
        raise BrandError(f"values: {errors_text(e)}") from None


def submission_made(store: Store, brand: str, project: str, files: list[str], pattern: str | None, submitted_by: str,
                    values: Mapping[str, Any] | SubmittedValues | None, note: str | None, revise: str | None,
                    cli: str) -> dict[str, Any]:
    """Submit work (FR-P2-06 to FR-P2-08): review the values against the pattern inside the project, as the
    submitter (whose access limits the references, BR-P2-07), keep the review as a StoredReview, then
    Store.submit, or Store.revise with `revise`. The store copies and hashes the files and refuses anything the
    project, the person or the submission's state does not allow, writing nothing. Returns the submission, the
    revision, the state, the full review and the person's next step. Nothing here decides (FR-P2-14)."""
    if not files:
        raise BrandError("give at least one file of the work")
    _outside_brands(store, files)
    checked = _values(values)
    with store.pinned():
        if revise is not None:
            pattern = _revised_pattern(store, brand, project, revise, pattern)
        elif not pattern:
            raise BrandError("give the pattern the work follows (get_patterns lists them)")
        given = checked or SubmittedValues()
        result = review(store, brand, pattern=pattern, colors=given.colors, pairs=given.pairs, fonts=given.fonts,
                        size=given.size, project=project, person=submitted_by)
        stored = record.stored_review(result)
        paths = [Path(f) for f in files]
        if revise is not None:
            made = store.revise(brand, project, revise, paths, submitted_by, stored, checked, note)
            sub = store.submission(brand, project, revise)
        else:
            sub, made = store.submit(brand, project, paths, pattern, submitted_by, stored, checked, note)
        state = workflow.state_of([r.id for r in store.revisions(brand, project, sub.id)],
                                  store.submission_decisions(brand, project, sub.id))
        about = _about(store, brand, store.core(brand).version)
        seen = _seen(store, brand, looking())   # the review is the submitter's; BRANDOS_AS may name someone who sees less
    revision = made.model_dump(exclude_none=True)
    return {**about, "project": project, "submission": sub.model_dump(exclude_none=True),
            "revision": {**revision, "review": _shown_review(revision["review"], seen)}, "state": state,
            "review": _shown_review(result, seen), "next_step": decide_step(cli, brand, project, sub.id)}


def brands_folders(store: Store) -> list[Path]:
    """The brands folder in use and the company repo's, by realpath: the folders Brand OS keeps its records in."""
    return [f.resolve() for f in [store.brands_dir, *([store.company_root / "brands"] if store.company_root else [])]]


def _outside_brands(store: Store, files: list[str]) -> None:
    """BrandError for a file whose realpath is inside a brands folder: a file of another submission or project is
    not new work, and copying it would show a hidden project's work to a person who may not see it (BR-P2-07)."""
    folders = brands_folders(store)
    for name in files:
        if any(Path(name).resolve().is_relative_to(folder) for folder in folders):
            raise BrandError(f"{name} is inside the brands folder; submit your own file from outside it")


def _revised_pattern(store: Store, brand: str, project: str, submission: str, pattern: str | None) -> str:
    """A revision keeps its submission's pattern: a different one is refused, none means the submission's."""
    own = store.submission(brand, project, submission).pattern
    if pattern and pattern != own:
        raise BrandError(f"{brand}/{project}/{submission} follows pattern '{own}', not '{pattern}'; a revision keeps "
                         "the pattern (submit new work for another pattern)")
    return own


def project_findings(store: Store, brand: str) -> list[Finding]:
    """`brandos validate` for the brand's projects, submissions, memory and exceptions (FR-P2-20): unknown people,
    missing files, hash mismatches, decisions re-checked, memory entries without a submission, clone-merge
    duplicates, expired exceptions (warnings). A record that cannot be read is an error naming it; nothing stops
    the rest being checked."""
    def problem(where: str, e: Exception) -> Finding:
        return Finding(severity="error", rule=RECORD_PROBLEM, message=f"{where}: {errors_text(e) if isinstance(e, ValidationError) else e}")

    names = store.projects(brand)
    out: list[Finding] = []
    company, today, rules, core = (store.company(), store.today(), store.rules(), store.core(brand)) if names else (None,) * 4
    decided: dict[tuple[str, str], list] = {}
    unread: set[tuple[str, str | None]] = set()   # (project, None): none of its submissions could be listed

    def read(where: str, get, *args):
        """get(*args), or None with the record's error added to `out`: one unreadable file stops nothing else."""
        try:
            return get(*args)
        except (ValueError, OSError) as e:
            out.append(problem(where, e))
            return None

    for name in names:
        folder = f"projects/{name}"
        current = read(f"{folder}/project.yaml", store.project, brand, name)
        history = read(f"{folder}/history.yaml", store.project_history, brand, name)
        entries = read(f"{folder}/exceptions.yaml", store.exception_log, brand, name)
        if current is not None and history is not None:
            try:
                sourced = _sourced(store, brand, core, name)
            except (ValueError, OSError) as e:
                out.append(problem(f"{folder}/patterns.yaml", e))
                sourced = _brand_patterns(store, brand)   # the exceptions are still checked against the brand's
            # an unreadable exceptions.yaml is reported above; the rest of the project is still checked
            out += checks.check_project(current, history, entries or [], company, today, rules, sourced)
        owner = current if current is not None else (history[-1].project if history else None)
        found = read(f"{folder}/submissions", store.submissions, brand, name)
        if found is None:
            unread.add((name, None))
            continue
        for s in found:
            where = f"{folder}/submissions/{s.id}"
            recorded = read(where, store.submission_decisions, brand, name, s.id)
            if recorded is None:
                unread.add((name, s.id))
                continue
            decided[(name, s.id)] = recorded
            revisions = read(where, store.revisions, brand, name, s.id)
            hashes = read(where, _file_hashes, store, brand, name, s.id, revisions) if revisions is not None else None
            if owner is not None and hashes is not None:
                out += checks.check_submission(s, revisions, recorded, hashes, company, owner)
    try:
        out += _memory_findings(store.memory(brand), decided, unread)
    except (ValueError, OSError) as e:
        out.append(problem("memory/index.yaml", e))
    return out


def _file_hashes(store: Store, brand: str, project: str, submission: str, revisions: list) -> dict[str, dict[str, str | None]]:
    return {r.id: store.file_hashes(brand, project, submission, r.id) for r in revisions}


def _memory_findings(memory: list, decided: dict[tuple[str, str], list], unread: set[tuple[str, str | None]]) -> list[Finding]:
    """checks.check_memory, less its "there is no submission" error for an entry whose submission could not be read:
    that record's error is already reported, and whether the submission exists is not known."""
    out = checks.check_memory(memory, decided)
    unknown = {f"{checks.MEMORY_FILE} entry {n} (" for n, e in enumerate(memory, start=1)
               if (e.project, e.submission) not in decided and ((e.project, None) in unread or (e.project, e.submission) in unread)}
    # an entry whose key is not in `decided` gets exactly one finding from check_memory: "there is no submission"
    return [f for f in out if not (f.rule == checks.MEMORY_RECORD and f.message.startswith(tuple(unknown)))] if unknown else out
