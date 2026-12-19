"""What every connector returns for a brand: plain functions over a Store that build result dicts.

The MCP adapter, the CLI and any later connector call these, so a check gives one result however it is reached
(BR-P0-02, ADR-001). Connectors only parse arguments, map errors and move bytes. Nothing here imports mcp, decides
on a proposal or writes a file.

Every result about one brand names the brand, the version read and its lineage, child first (FR-P0-10).
"""
from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import ValidationError

from .builder import book, fonts, logo, names, palettes, rivals, starter, steps, strategy, voice
from .builder.contracts import PaletteAnswers, StrategyDraft, TypeAnswers, VoiceGuide
from .checks import check_core
from .checks import check_design as run_design_checks
from .errors import BrandError
from .models import REQUIRED_LOGO_KINDS, Core, DesignPair, Finding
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
