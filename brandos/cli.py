"""Commands for people. Approving, rejecting and rolling back only happen here.

The other commands call the same core functions as every connector (BR-P0-02): review() for a design review,
the store for brand files (BR-P0-04) and scaffold.py for a new company repo. Never import brandos.adapters or
brandos.server here: without the mcp extra, importing them exits the process.
"""
import argparse
import getpass
import json
import os
import re
import sys
from pathlib import Path
from typing import get_args

import yaml
from pydantic import TypeAdapter, ValidationError

from . import scaffold, service
from .art import Answers, suggest
from .checks import check_core
from .layout import find_company_root
from .builder.contracts import PaletteAnswers, StrategyDraft, TypeAnswers, VoiceGuide
from .models import (
    LOGO_FILE_TYPES,
    MAX_ASSET_BYTES,
    REQUIRED_LOGO_KINDS,
    RIVAL_FILE_TYPES,
    STEP_ORDER,
    ChangeSet,
    Competitor,
    Config,
    Core,
    Engine,
    ExampleKind,
    FileName,
    Finding,
    Item,
    LogoVersion,
    PROJECT_REF,
    REVISION_REF,
    SUBMISSION_REF,
    Pair,
    Patterns,
    Project,
    ProjectStatus,
    Rival,
    RivalExample,
    Rule,
    SubmittedValues,
)
from .projects.contracts import STATES
from .review import review
from .store import LOCAL, BrandError, Store, errors_text
from .studio import Studio
from .studio.dashboard import render


EXIT_FAILED = 1  # a check failed: review found a code error, or validate found an invalid file, setting or palette
EXIT_ERROR = 2   # bad input or a Brand OS error in review; a usage error; a command that needs a terminal
ENGINES = get_args(Engine)
STAGES = get_args(get_args(Rule.model_fields["stages"].annotation)[0])  # the stages review_design accepts
EXIT_CODES = """exit codes:
  0  done; every check passed
  1  a check failed: review found a code-check error; validate found an invalid brand file, setting, palette or
     logo; a builder check (strategy, names, voice, logo-check) failed.
     Other commands also exit 1 when they refuse or stop (nothing changed).
  2  usage error or bad input; review and builder also exit 2 for a Brand OS error (unknown brand, bad file).
     approve, reject, rollback, art, studio decide, rival, logo, patterns, project new and change, the
     submission decisions and withdraw, and exception add and end exit 2 without a person at a terminal."""


def _safe(value) -> str:
    """Show text so it cannot move the cursor or hide anything: control characters become visible escapes."""
    text = str(value)
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)


SPACE_RUN = re.compile(r" {3,}")


def _q(value) -> str:
    """A value in quotes as a person reads it on a decision screen: control characters escaped (_safe), and a run of
    3 or more spaces shown as ␠×N, so a long run cannot push text onto a new line that looks like another change."""
    return f"\"{SPACE_RUN.sub(lambda m: f'␠×{len(m.group())}', _safe(value))}\""


def _cli_name() -> str:
    return os.environ.get("BRANDOS_CLI", "brandos")


def _show(findings) -> None:
    for f in findings:
        print(f"  {f.severity.upper():7} {f.rule}: {_safe(f.message)}")
    if not findings:
        print("  All code checks passed.")


def _shown(value) -> str:
    """One value of a change, as a person reads it: an item's value and status, a list of pairs or competitors."""
    if value is None:
        return "(none)"
    if isinstance(value, Item):
        return f"{_q(value.value)} ({', '.join(x for x in (getattr(value, 'role', None), value.status) if x)})"
    if isinstance(value, list):
        return "; ".join(f"{_safe(x.foreground)} on {_safe(x.background)} ({x.use})" if isinstance(x, Pair) else
                         f"{_q(x.name)} {x.lead_color}" if isinstance(x, Competitor) else _q(x) for x in value) or "(empty)"
    return _q(value)


def _status_of(core: Core | None, path: str) -> str:
    """' (locked)' when the change touches a locked item of the brand as it is now: it needs its own evidence."""
    section, _, key = path.partition(".")
    item = getattr(core, section).get(key) if core is not None and key else None
    return f" ({item.status})" if item is not None and item.status == "locked" else ""


def _show_change_set(p: ChangeSet, core: Core | None = None) -> None:
    """The approve and reject screen of a change set: every change with its op, path, old and new value, the reason
    it carries and its own evidence, before a person types the id (FR-BB-09, ADR-008). A set or remove on a locked
    item is marked, so the person sees which changes the evidence has to carry."""
    print(f"Change set: {len(p.changes)} change{'' if len(p.changes) == 1 else 's'}, approved or rejected together")
    for i, c in enumerate(p.changes, 1):
        new = "(removed)" if c.op == "remove" else _shown(c.item if c.op == "add" else c.value)
        print(f"{i:3}. {c.op:7} {_safe(c.path)}{_status_of(core, c.path)}\n"
              f"       from      {_shown(getattr(c, 'old', None))}\n       to        {new}")
        if c.op == "add":
            print(f"       reason    {_q(c.item.reason)}")
        elif c.op == "set" and c.path != "name":
            print(f"       reason    {_q(c.reason) if c.reason else '(keeps the current reason)'}")
        if getattr(c, "evidence", None):
            print(f"       evidence  {'; '.join(_q(e) for e in c.evidence)}")


def _who() -> str:
    """The login name, for the record. It is what the terminal reports, not a verified identity."""
    try:
        return getpass.getuser()
    except (OSError, KeyError):
        return "unknown"


def _confirm(prompt: str, expected: str) -> bool:
    try:
        return input(prompt).strip() == expected
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def _art(store: Store) -> int:
    """Ask the art dialogue at the terminal and print ranked suggestions."""
    if not sys.stdin.isatty():
        print("'art' asks questions, so it needs a person at a terminal.", file=sys.stderr)
        return 2
    catalog, dialogue = store.art()
    answers: dict = {}
    try:
        for q in dialogue.questions:
            single = not q.free and (q.multi or 1) == 1
            print(f"\n{q.ask}\n  ({q.why})")
            for key, text in q.options.items():
                print(f"  {key:13} {text}")
            print("  (press Enter to skip" + ("" if single else "; separate several answers with spaces") + ")")
            while True:
                raw = [v.strip() for v in input("> ").replace(",", " ").split() if v.strip()]
                if q.id != "region":
                    raw = [v for v in raw if v != "none"]
                if single and len(raw) > 1:
                    print("  pick one")
                    continue
                value = (raw[0] if raw else None) if single else raw
                try:
                    trial = Answers(**{**answers, q.id: value})
                    suggest(catalog, dialogue, trial)
                    answers[q.id] = value
                    break
                except ValidationError as e:
                    print(f"  {errors_text(e)}")
                except ValueError as e:
                    print(f"  {e}")
    except (EOFError, KeyboardInterrupt):
        print("\nStopped; nothing was saved.")
        return 130
    result = suggest(catalog, dialogue, Answers(**answers))
    for kind in ("mediums", "styles"):
        print(f"\nSuggested {kind}:")
        for f in result[kind]:
            era = f" [{f['era']}]" if f.get("era") else ""
            print(f"  {f['name']} ({f['id']}){era}, score {f['score']}: {'; '.join(f['why']) or 'no strong match'}")
            print(f"      {f['traits']}")
            for w in f["watch_out"]:
                print(f"      watch out: {w}")
            if f["rules"]:
                print(f"      rules: {', '.join(f['rules'])}")
    print("\nRules for every choice: " + ", ".join(result["rules_for_every_choice"]))
    print("\nNext: offer two or three pairings of one medium and one style, sketch each in a real layout, "
          "then record the choice as a proposal on art.medium and art.style for approval.")
    print(result["basis"])
    return 0


def _art_summary(store: Store) -> str:
    catalog, _ = store.art()
    return f"{len(catalog.mediums)} mediums and {len(catalog.styles)} styles loaded"


def _patterns_summary(store: Store, brand: str) -> str:
    found = store.patterns(brand)
    return f"{len(found.patterns)} patterns (v{found.version})" if found else "none (patterns.yaml is optional)"


def _lineage(store: Store, brand: str) -> str:
    """'Acme Kids v0.1, extends acme v1.0': the brand and every brand it reads from (FR-P0-10)."""
    chain = store.lineage(brand)
    return "".join(f", extends {ref.id} v{ref.version}" for ref in chain[1:])


def _company_settings(store: Store, with_people: bool) -> tuple[int, Config | None]:
    """Check brandos.toml (and company.yaml when asked) and load every rule with those settings, so an unknown id
    in rules.off or a bad company rule fails here (FR-P0-03, FR-P0-04, FR-P0-05). Returns (problems, settings)."""
    root = store.company_root
    print(f"Company repo: {root}" if root else "Company repo: none (no brandos.toml found; default settings)")
    problems, config = 0, None
    try:
        config = store.config
        print(f"  settings: {len(config.rules.off)} rules off, {len(config.rules.folders)} company rule folders")
        print(f"  rules: {len(store.rules())} rules switched on and {len(store.conflicts())} conflicts loaded")
    except (ValueError, OSError) as e:
        problems += 1
        print(f"  ERROR   settings: {_safe(e)}")
    if with_people and root:
        try:
            company = store.company()
            print(f"  people: {len(company.people)} in company.yaml" if company else "  people: no company.yaml")
        except (ValueError, OSError) as e:
            problems += 1
            print(f"  ERROR   people: {_safe(e)}")
    return problems, config


def _validate_brand(store: Store, brand: str, config: Config | None) -> int:
    """Every file of one brand; the number of problems. A core.yaml that cannot be read raises."""
    problems = 0
    core = store.core(brand)
    print(f"{_safe(core.name)} v{core.version}{_safe(_lineage(store, brand))}: core.yaml is valid")
    for label, load in (("art", lambda: _art_summary(store)),
                        ("decisions", lambda: f"{len(store.decisions(brand))} decisions recorded"),
                        ("proposals", lambda: f"{len(store.proposals(brand, None))} proposals on file"),
                        ("patterns", lambda: _patterns_summary(store, brand)),
                        ("projects", lambda: f"{len(store.projects(brand))} projects")):
        try:
            print(f"  {label}: {load()}")
        except (ValueError, OSError) as e:
            problems += 1
            print(f"  ERROR   {label}: {_safe(e)}")
    if warning := store.edited_by_hand(brand):
        print(f"  WARNING {warning}")
    problems += _validate_rivals_and_logo(store, brand)
    problems += _validate_projects(store, brand)
    if config is None:
        print("Palette checks: not run, because the company settings did not load.")
        return problems + 1
    findings = check_core(core, config)
    print("Palette checks:")
    _show(findings)
    return problems + any(f.severity == "error" for f in findings)


def _validate_rivals_and_logo(store: Store, brand: str) -> int:
    """Rival folders against core.competitors (warnings, FR-BB-11) and the logo check once the brand has a logo
    (FR-BB-07): a wrong colour or an unreadable file in its own logo fails; a logo not finished yet, or one inherited
    from a parent, only warns (service.logo_validation)."""
    problems = 0
    try:
        found = service.rivals_view(store, brand)
        print(f"  rivals: {len(found['rivals'])} rival folders")
        for w in found["warnings"]:
            print(f"  WARNING {_safe(w)}")
    except (ValueError, OSError) as e:
        problems += 1
        print(f"  ERROR   rivals: {_safe(e)}")
    try:
        result = service.logo_validation(store, brand)
    except (ValueError, OSError) as e:
        print(f"  ERROR   logo: {_safe(e)}")
        return problems + 1
    if not result["has_logo"]:
        print(f"  logo: none yet - a person adds versions: see {_cli_name()} logo add --help")
        return problems
    print("Logo checks" + (f" (logo inherited from {result['inherited_from']}):" if result["inherited_from"] else ":"))
    _show([Finding.model_validate(f) for f in result["findings"]])
    return problems + (not result["passed"])


def _validate(store: Store, brand: str | None) -> int:
    """One brand with the company settings, or (no brand) brandos.toml, company.yaml and every brand."""
    with store.pinned():
        print(f"Brands folder: {store.brands_dir}")
        problems, config = _company_settings(store, with_people=brand is None)
        if brand is not None:
            return int(_validate_brand(store, brand, config) + problems > 0)
        for b in store.brands():
            try:
                problems += _validate_brand(store, b, config)
            except (ValueError, OSError) as e:
                problems += 1
                print(f"ERROR   {b}: {_safe(e)}")
        if not store.brands():
            print("No brands yet.")
        return int(problems > 0)


def _pairs(values: list[str]) -> list:
    """FG:BG[:use] from the command line, validated like the MCP tool's pairs."""
    pairs = []
    for i, value in enumerate(values):
        parts = value.split(":")
        if len(parts) not in (2, 3):
            raise BrandError(f"--pairs item {i + 1} '{value}' must be FOREGROUND:BACKGROUND or FOREGROUND:BACKGROUND:USE")
        pairs.append(dict(zip(("foreground", "background", "use"), parts)))
    return service.design_pairs(pairs)


def _review_md(result: dict) -> str:
    """The review() result as Markdown for a person: the same content as the json format. Every value from the
    result is escaped, so brand, rule and pattern text cannot become a link, an image, HTML or a heading."""
    m = scaffold.markdown_text

    def ref(r: dict) -> str:
        problem = f": {m(r['problem'])}" if r.get("problem") else ""
        return (m(r.get("path") or r["ref"]) + (f" ({m(r['note'])})" if r.get("note") else "")
                + ("" if r.get("found", True) else f" - not found{problem}"))

    lines = [f"# Review of {m(result['brand'])} v{m(result['version'])}"]
    if len(result["lineage"]) > 1:
        lines.append("Reads from: " + ", ".join(f"{m(r['id'])} v{m(r['version'])}" for r in result["lineage"]))
    lines += ["", "## Code checks", "Passed." if result["passed_code_checks"] else "Failed."]
    lines += [f"- {f['severity'].upper()} {m(f['rule'])}: {m(f['message'])}" + (
              f" (was {f['was']}; exception {f['exception']}, owner {m(f['owner'])}, until {f['until']}: {m(f['reason'])})"
              if f["severity"] == "excepted" else "") for f in result["code_findings"]]
    lines += _in_project_md(result) if result.get("project") else []
    if pattern := result["pattern"]:
        lines += ["", f"## Pattern: {m(pattern['name'])} ({m(pattern['id'])})"]
        for key in ("must", "free", "avoid"):
            lines += [f"- {key}: {m(item)}" for item in pattern.get(key, [])]
        for key in ("approved", "discouraged"):
            lines += [f"- {key} reference: {ref(r)}" for r in pattern.get(key, [])]
    elif result.get("patterns_to_consider"):
        lines += ["", "## Patterns to consider"]
        lines += [f"- {m(p['id'])}: {m(p['name'])}" for p in result["patterns_to_consider"]]
    lines += ["", "## Judge now"]
    lines += [f"- {m(r['id'])} ({m(r['level'])}): {m(r['check'])}" for r in result["judge_now"]] or ["- none"]
    lines += ["", "## For people"]
    lines += [f"- {m(r['id'])} ({m(r['level'])}): {m(r['check'])}" for r in result["for_people"]["first"]]
    if also := result["for_people"]["also"]:
        lines.append("- also: " + ", ".join(m(a) for a in also))
    lines += ["", "## Not checked"] + [f"- {m(item)}" for item in result["not_checked"]]
    lines += ["", "## How to report"] + [f"{i}. {m(step)}" for i, step in enumerate(result["how_to_report"], 1)]
    return "\n".join(_safe(line) for line in lines)


def _in_project_md(result: dict) -> list[str]:
    """What a review inside a project adds (FR-P2-16, FR-P2-18): earlier work to compare with and the exceptions."""
    m = scaffold.markdown_text

    def refs(title: str, items: list[dict]) -> list[str]:
        return [f"- {title}: {m(r['project'])}/{r['submission']}/{r['revision']} ({r['date'][:10]}): {m(r['reason'])}"
                for r in items]

    lines = ["", f"## In project {m(result['project'])}"]
    lines += refs("approved", result["references"]) + refs("discouraged", result["discouraged"])
    lines += [f"- withheld: {m(w)}" for w in result["references_withheld"]]
    lines += [f"- expired exception {e}: ignored" for e in result["expired_exceptions"]]
    lines += [f"- {m(n)}" for n in result["exceptions_not_applied"]]
    return lines if len(lines) > 2 else [*lines, "- no earlier work of this pattern to compare with"]


def _review(store: Store, args) -> int:
    """The same result as MCP review_design for the same input (BR-P0-02, FR-P0-13). Exit 1 when a code check found
    an error, 2 when the input or the brand cannot be reviewed."""
    try:
        person = service.looking(args.as_person) if args.project else args.as_person  # BRANDOS_AS only in a project
        result = review(store, args.brand, pattern=args.pattern, colors=args.colors, pairs=_pairs(args.pairs),
                        fonts=args.fonts, size=args.size, engine=args.engine, stage=args.stage, project=args.project,
                        person=person)
    except (ValueError, OSError) as e:  # BrandError is a ValueError
        print(f"Error: {_safe(e)}", file=sys.stderr)
        return EXIT_ERROR
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.format == "json" else _review_md(result))
    return EXIT_FAILED if not result["passed_code_checks"] else 0


def _migrate(store: Store, brand: str | None) -> int:
    changed = store.migrate(brand)
    for path in changed:
        print(f"Upgraded {path}; the old file is kept in history/")
    problems = _records_current(store, brand)
    if not changed and not problems:
        print("Every file is current; nothing changed.")
    return int(problems > 0)


def _studio(store: Store, args) -> int:
    studio = Studio(store)
    if args.studio_command == "list":
        for run in studio.runs():
            s = studio.status(run)
            print(f"{run}  {_safe(s['run']['title'])}  tasks done {s['tasks'].get('done', 0)}/{len(s['task_list'])}"
                  f"  open {len(s['open_disagreements'])}  waiting for you {len(s['needs_a_person'])}")
        return 0
    if args.studio_command == "status":
        s = studio.status(args.run)
        print(f"{_safe(s['run']['title'])} ({args.run}): " + ", ".join(f"{k} {v}" for k, v in s["tasks"].items()))
        for t in s["task_list"]:
            print(f"  {t['status']:8} {t['id']}")
        print(f"Open disagreements: {', '.join(s['open_disagreements']) or 'none'}")
        print(f"Waiting for you: {', '.join(s['needs_a_person']) or 'none'}")
        print(f"Tokens: {s['usage']['input_tokens'] + s['usage']['output_tokens']}" + (" (over budget)" if s["over_budget"] else ""))
        return 0
    if args.studio_command == "report":
        r = studio.report(args.run)
        q = r["brand_quality"]["score_out_of_100"]
        print(f"{_safe(r['title'])}: brand quality {q if q is not None else 'not scored yet'} / 100")
        for d in r["brand_quality"]["by_dimension"]:
            print(f"  {d['name']:22} evaluator {d['evaluator'] if d['evaluator'] is not None else '-':>3}  reviewers {d['reviewer_mean'] or '-'}")
        print(f"Market performance: {r['market_performance']}")
        if args.html:
            with open(args.html, "w", encoding="utf-8") as f:
                f.write(render(studio, args.run))
            print(f"Dashboard written to {args.html}")
        return 0
    item = next((d for d in studio.disagreements(args.run) if d.id == args.item), None)
    if not item or item.status != "needs_human":
        print(f"'{_safe(args.item)}' is not waiting for a person.", file=sys.stderr)
        return 1
    if not sys.stdin.isatty():
        print("'studio decide' needs a person at a terminal.", file=sys.stderr)
        return 2
    print(f"{item.id} ({item.kind}, {item.trigger}): {_safe(item.summary)}")
    for p in item.positions:
        print(f"  - {_safe(p)}")
    try:
        choice = input("Type approve or reject: ").strip()
        note = input("Why (one line): ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nNothing changed.")
        return 1
    if choice not in ("approve", "reject") or not note:
        print("Nothing changed.")
        return 1
    studio.decide(args.run, item.id, choice, note, _who())
    print("Decision recorded.")
    return 0


# --- the Brand Builder: read-only checks and suggestions (FR-BB-14), the same results as the MCP tools ----------

MAX_ANSWERS_BYTES = 1024 * 1024  # an answers file is a few lines; anything this large is a mistake


def _read_answers(path: str | None, model, what: str):
    """A YAML or JSON file (or - for stdin) validated as `model`; no file gives the model's defaults. Only a regular
    file of at most MAX_ANSWERS_BYTES is read, so a device such as /dev/zero is refused at once."""
    if path is None:
        return model()
    if path != "-" and not Path(path).is_file():
        raise BrandError(f"{what} {path} is not a regular file")
    if path != "-" and Path(path).stat().st_size > MAX_ANSWERS_BYTES:
        raise BrandError(f"{what} {path} is larger than {MAX_ANSWERS_BYTES // (1024 * 1024)} MB")
    try:
        if path == "-":
            text = sys.stdin.read(MAX_ANSWERS_BYTES + 1)
        else:
            with open(path, encoding="utf-8") as f:
                text = f.read(MAX_ANSWERS_BYTES + 1)
        if len(text.encode("utf-8")) > MAX_ANSWERS_BYTES:  # it grew after the size check, or came on stdin
            raise BrandError(f"{what} {path} is larger than {MAX_ANSWERS_BYTES // (1024 * 1024)} MB")
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise BrandError(f"{what} {path} is not valid YAML or JSON: {e}") from None
    if not isinstance(data, dict):
        raise BrandError(f"{what} {path} must hold a mapping of answers, such as audience: ...")
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise BrandError(f"{what} {path}: {errors_text(e)}") from None


HEX_VALUE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _m(value) -> str:
    """Brand or agent text as itself in Markdown, so it cannot become a link, an image, HTML or a heading. A hex
    colour is shown as it is, so it can be copied. Program text (the steps' how, dialogue questions) is not escaped."""
    text = str(value)
    return text if HEX_VALUE.match(text) else scaffold.markdown_text(text)


def _check_md(title: str, result: dict) -> list[str]:
    lines = [f"# {title}", "Passed." if result["passed"] else "Failed."]
    lines += [f"- {f['severity'].upper()} {_m(f['rule'])}: {_m(f['message'])}" for f in result["findings"]]
    if result.get("judge"):
        lines += ["", "## Still to judge", *(f"- {_m(r)}" for r in result["judge"])]
    if result.get("person"):
        lines += ["", "## For a person", *(f"- {_m(x)}" for x in result["person"])]
    return lines + _changes_md(result)


def _change_md(c: dict) -> str:
    if c["op"] == "remove":
        return f"- remove {_m(c['path'])}"
    if c["op"] == "add":
        return f"- add {_m(c['path'])}: {_m(c['item']['value'])}"
    if c["op"] == "replace":
        return f"- replace {_m(c['path'])}: {len(c['value'])} entries"
    return f"- set {_m(c['path'])}: {_m(c['value'])}"


def _changes_md(result: dict) -> list[str]:
    if "changes" not in result:
        return []
    lines = ["", "## Changes to propose", *([_change_md(c) for c in result["changes"]] or ["- none: the brand already holds this"])]
    if result.get("needs_evidence"):
        lines.append("- needs its own evidence (locked): " + ", ".join(_m(x) for x in result["needs_evidence"]))
    return lines


def _about_md(result: dict) -> str:
    chain = ", ".join(f"{_m(r['id'])} v{_m(r['version'])}" for r in result["lineage"])
    return f"Brand: {chain}"


def _builder_md(command: str, result: dict) -> list[str]:
    """The builder result as Markdown for a person: the same content as --format json, brand text escaped."""
    if command == "steps":
        lines = [f"# Builder steps for {_m(result['brand'])}", _about_md(result), ""]
        for i, s in enumerate(result["steps"], 1):
            mark = "  <- next" if s["step"] == result["next"] else ""
            lines.append(f"{i}. {s['step']}: {s['status'].replace('_', ' ')}{mark}")
            lines += [f"   - waiting: {', '.join(s['proposals'])}"] if s.get("proposals") else []
            lines += [f"   - {s['note']}"] if s.get("note") else []
            lines.append(f"   - how: {s['how']}")
        return lines + ([] if result["next"] else ["", "Every step is approved."])
    if command == "dialogue":
        lines = [f"# The {result['step']} step", "", f"Rules: {', '.join(result['rules'])}", ""]
        for i, q in enumerate(result["questions"], 1):
            lines.append(f"{i}. {q['ask']} ({q['kind']}, id {q['id']})")
            lines.append(f"   - why: {q['why']}")
            lines += [f"   - {k}: {v}" for k, v in q.get("options", {}).items()]
            lines += [f"   - fills {q['fills']}"] if q.get("fills") else []
        return [*lines, "", f"After: {result['after']}"]
    if command in ("strategy", "voice", "logo-check"):
        lines = _check_md({"strategy": "Strategy check", "voice": "Voice check", "logo-check": "Logo check"}[command], result)
        return lines if "brand" not in result else [lines[0], _about_md(result), *lines[1:]]
    if command == "names":
        lines = ["# Name check", _about_md(result)]
        for n in result["names"]:
            lines += ["", f"## {_m(n['name'])}: {'passed' if n['passed'] else 'failed'}"]
            lines += [f"- {f['severity'].upper()} {_m(f['rule'])}: {_m(f['message'])}" for f in n["findings"]]
            lines += [f"- for a person: {_m(x)}" for x in n["person"]]
        return lines
    if command == "colors":
        lines = ["# Palettes", _about_md(result)]
        for p in result["palettes"]:
            lines += ["", f"## {p['id']}"]
            lines += [f"- {c['key']} {c['value']} ({c['role']}): {_m(c['why'])}" for c in p["colors"]]
            lines.append("- pairs: " + ", ".join(f"{x['foreground']} on {x['background']} ({x['use']})" for x in p["pairs"]))
            lines += [f"- passed {_m(c['rule'])}: {_m(c['subject'])} {c['value']:g} (limit {c['limit']:g})" for c in p["checks"]]
            lines += _changes_md(p)[1:]
        lines += ["", "## Blocked", *(f"- {_m(b)}" for b in result["blocked"])] if result["blocked"] else []
        return lines if result["palettes"] or result["blocked"] else [*lines, "", "No palette."]
    if command == "type":
        lines = ["# Type pairs", _about_md(result)]
        for p in result["pairs"]:
            lines += ["", f"## {_m(p['display'])} with {_m(p['body'])}", *(f"- {_m(w)}" for w in p["why"])]
            lines += [f"- licence: {_m(n['family'])} {n['license']}, read at {_m(n['license_source'])} on {n['checked']}"
                      for n in p["licenses"]]
            lines += _changes_md(p)[1:]
        return [*lines, "", *(f"For a person: {_m(x)}" for x in result["person"])]
    if command == "logo-brief":
        return [result["brief"], "", f"Next: {result['next']}"]
    # starter: the draft as the YAML a person would write
    head = ["# Starter patterns", _about_md(result), "", result["next"], "", "```yaml"]
    return [*head, yaml.safe_dump(result["patterns"], sort_keys=False, allow_unicode=True).rstrip(), "```"]


def _builder(store: Store, args) -> int:
    """The same result as the MCP tool for the same input (BR-P0-02). Exit 1 when a check failed, 2 when the input
    or the brand cannot be read."""
    c = args.builder_command
    try:
        if c == "steps":
            result = service.builder_steps_view(store, args.brand)
        elif c == "dialogue":
            result = service.dialogue_view(store, args.step)
        elif c == "strategy":
            result = service.strategy_report(store, _read_answers(args.draft, StrategyDraft, "draft"), args.brand)
        elif c == "voice":
            result = service.voice_report(store, _read_answers(args.guide, VoiceGuide, "guide"), args.brand)
        elif c == "names":
            result = service.names_report(store, args.brand, args.names)
        elif c == "colors":
            result = service.palette_suggestions(store, args.brand, _read_answers(args.answers, PaletteAnswers, "answers"), args.count)
        elif c == "type":
            result = service.type_suggestions(store, args.brand, _read_answers(args.answers, TypeAnswers, "answers"))
        elif c == "logo-brief":
            result = service.logo_brief_view(store, args.brand)
        elif c == "logo-check":
            result = service.logo_report(store, args.brand)
        else:
            result = service.starter_view(store, args.brand)
    except (ValueError, OSError) as e:  # BrandError and ValidationError are ValueErrors
        print(f"Error: {_safe(errors_text(e) if isinstance(e, ValidationError) else e)}", file=sys.stderr)
        return EXIT_ERROR
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print("\n".join(_safe(part) for line in _builder_md(c, result) for part in line.split("\n")))
    failed = (not result["passed"]) if "passed" in result else c == "names" and not all(n["passed"] for n in result["names"])
    return EXIT_FAILED if failed else 0


# --- person commands: rivals, logo files and starter patterns (FR-BB-07, 08, 13; BR-BB-01) ----------------------

class BadInput(BrandError):
    """Input a person can fix before anything is asked or written: exit 2 (usage error or bad input)."""


def _checked_file(path: str, types: tuple[str, ...]) -> Path:
    """A person's file, checked before they are asked for the brand id: a regular file, not empty, at most
    MAX_ASSET_BYTES, with a plain name and one of the allowed extensions (the store copies it in under that name)."""
    source = Path(path)
    ends = "/".join(f".{t}" for t in types)
    if not source.is_file():
        raise BadInput(f"{path} is not a file")
    try:
        TypeAdapter(FileName(types)).validate_python(source.name)
    except ValidationError:
        raise BadInput(f"'{_safe(source.name)}' cannot be copied in under that name: rename the file to a plain "
                       f"lower-case name ending in {ends}, such as logo{'.' + types[0]}") from None
    size = source.stat().st_size
    if size == 0:
        raise BadInput(f"{path} is empty")
    if size > MAX_ASSET_BYTES:
        raise BadInput(f"{path} is {size / (1024 * 1024):.1f} MB; the largest file Brand OS copies in is "
                       f"{MAX_ASSET_BYTES // (1024 * 1024)} MB")
    return source


def _person_confirms(args, lines: list[str]) -> bool:
    """Show what will be written, then ask for the brand id typed in full."""
    for line in lines:
        print(_safe(line))
    return _confirm(f"Type {args.brand} to write it: ", args.brand)


def _rival(store: Store, args) -> list[str] | None:
    if args.rival_command == "add":
        rival = Rival(schema_version=1, id=args.rival, name=args.name, lead_color=args.lead_color, site=args.site)
        shown = [f"Add rival {rival.id} to {args.brand}:", f"  name        {_q(rival.name)}",
                 f"  lead colour {rival.lead_color}", f"  site        {_q(rival.site) if rival.site else '(none)'}"]
        if not _person_confirms(args, shown):
            return None
        path = store.add_rival(args.brand, rival)
        notes = service.rivals_view(store, args.brand)["warnings"]
        return [f"Added {path}.", *(f"WARNING {w}" for w in notes)]
    source = _checked_file(args.file, RIVAL_FILE_TYPES) if args.file else None
    example = RivalExample(file=source.name if source else None, link=args.link, kind=args.kind, source=args.source,
                           seen=args.seen, added_by=_who())
    shown = [f"Add an example to rival {args.rival} of {args.brand}:",
             f"  {'file' if source else 'link'}        {_q(source if source else example.link)}",
             f"  kind        {example.kind}", f"  found at    {_q(example.source)} on {example.seen}",
             f"  added by    {_q(example.added_by)}",
             "  It is evidence for comparison, never a template (BR-BB-04)."]
    if not _person_confirms(args, shown):
        return None
    updated = store.add_rival_example(args.brand, args.rival, example, source)
    return [f"Added. Rival {updated.id} has {len(updated.examples)} example{'' if len(updated.examples) == 1 else 's'}."]


def _logo(store: Store, args) -> list[str] | None:
    if args.logo_command == "add":
        source = _checked_file(args.file, LOGO_FILE_TYPES)
        version = LogoVersion(id=args.version, kind=args.kind, file=source.name, colors=args.colors, background=args.background)
        shown = [f"Add logo version {version.id} to {args.brand}:", f"  kind        {version.kind}",
                 f"  file        {_q(source)} (copied in as {version.file})",
                 f"  colours     {', '.join(version.colors) or '(none named)'}",
                 f"  background  {version.background or '(none named)'}"]
        if not _person_confirms(args, shown):
            return None
        record = store.add_logo_version(args.brand, version, source)
        return [f"Added. The logo has {len(record.versions)} version{'' if len(record.versions) == 1 else 's'}.",
                f"Check it with: {_cli_name()} builder logo-check {args.brand}"]
    shown = [f"Set the logo sizes of {args.brand}:", f"  minimum size  {args.min_px} px",
             f"  clear space   {args.clear_space:g} x the logo's height"]
    if not _person_confirms(args, shown):
        return None
    record = store.set_logo_size(args.brand, args.min_px, args.clear_space)
    return [f"Set. Minimum size {record.min_size_px} px, clear space {record.clear_space:g}."]


def _patterns(store: Store, args) -> list[str] | None:
    current = store.patterns(args.brand)
    if current is not None and current.patterns:
        raise BrandError(f"brand '{args.brand}' already has patterns; a person edits them in patterns.yaml")
    draft = service.starter_view(store, args.brand)["patterns"]
    shown = [f"Write these starter patterns to {args.brand}'s patterns.yaml:", "",
             *yaml.safe_dump(draft, sort_keys=False, allow_unicode=True).splitlines(), "",
             "They are a draft built from the approved brand: edit them to fit real work."]
    if not _person_confirms(args, shown):
        return None
    path = store.start_patterns(args.brand, Patterns.model_validate(draft))
    return [f"Wrote {path}."]


PERSON_COMMANDS = {"rival": _rival, "logo": _logo, "patterns": _patterns}


def _person(store: Store, args) -> int:
    """A command that writes a brand record a person owns: a terminal and the typed brand id, or nothing changes."""
    name = f"{args.command} {getattr(args, f'{args.command}_command')}"
    if not sys.stdin.isatty():
        print(f"'{name}' writes a brand record, so it needs a person at a terminal.", file=sys.stderr)
        return EXIT_ERROR
    try:
        done = PERSON_COMMANDS[args.command](store, args)
    except (BadInput, ValidationError) as e:  # bad input: nothing was asked and nothing changed
        print(f"Error: {_safe(errors_text(e) if isinstance(e, ValidationError) else e)}", file=sys.stderr)
        return EXIT_ERROR
    if done is None:
        print("Nothing changed.")
        return EXIT_FAILED
    for line in done:
        print(_safe(line))
    return 0


def _book_target(store: Store, out: str, force: bool, what: str = "book") -> Path:
    """Where `brandos book --out` (and `project brief --out`) may write: never inside a brands folder (the one in
    use, or the company repo's), never through a link, never over a folder, and over an existing file only with
    --force."""
    target = Path(out)
    if target.is_symlink():
        raise BrandError(f"{out} is a link; give a plain file path")
    if target.is_dir():
        raise BrandError(f"{out} is a folder; give a file path, such as {Path(out) / f'brand-{what}.html'}")
    where = target.resolve()
    for folder in service.brands_folders(store):
        if where.is_relative_to(folder):
            raise BrandError(f"{out} is inside the brands folder {folder}; write the {what} somewhere else")
    if _hard_linked(target):
        raise BrandError(f"{out} is a hard link (it may be a brand file); give a plain file path")
    if target.exists() and not force:
        raise BrandError(f"{out} already exists; add --force to replace it")
    if not where.parent.is_dir():
        raise BrandError(f"{where.parent} is not a folder")
    return where


def _hard_linked(target: Path) -> bool:
    """A file with a second name: writing it with --force would change the other file too, a brand file perhaps."""
    try:
        return target.is_file() and target.stat().st_nlink > 1
    except OSError:
        return False


def _target_changed(out: str, target: Path) -> bool:
    """Checked again right before opening: a link or a hard link put in place since _book_target is not written."""
    if Path(out).is_symlink() or target.is_symlink() or _hard_linked(target):
        print(f"Error: {_safe(out)} is a link; give a plain file path", file=sys.stderr)
        return True
    return False


def _book(store: Store, args) -> int:
    """Print the book, or write it to --out once every refusal in _book_target has passed. The link check is
    repeated right before opening, so a link put in place meanwhile is not followed. One plain write, no temp file
    (CR-12 rejected: cli.py renames and deletes nothing)."""
    try:
        target = _book_target(store, args.out, args.force) if args.out else None
    except BrandError as e:
        print(f"Error: {_safe(e)}", file=sys.stderr)
        return EXIT_ERROR
    html = service.brand_book(store, args.brand)
    if target is None:
        sys.stdout.write(html)
        return 0
    if _target_changed(args.out, target):
        return EXIT_ERROR
    with open(target, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote the brand book to {_safe(args.out)}. Open it in a browser; print it to make a PDF.")
    return 0


def _builder_parser(sub) -> None:
    fmt = {"choices": ("md", "json"), "default": "md", "help": "md for people (default), json for tools"}
    b = sub.add_parser("builder", help="the brand builder's checks and suggestions (read-only)", epilog=EXIT_CODES,
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    b_sub = b.add_subparsers(dest="builder_command", required=True)
    for name, text, brand in (("steps", "every builder step with its status and the next one", True),
                              ("dialogue", "the questions for one step", False),
                              ("strategy", "check a draft strategy", False),
                              ("names", "check name options", True),
                              ("voice", "check a voice guide", False),
                              ("colors", "suggest palettes that pass every check", True),
                              ("type", "suggest display and body font pairs", True),
                              ("logo-brief", "a logo brief for a designer or AI tool", True),
                              ("logo-check", "check the brand's logo files", True),
                              ("starter", "a draft patterns.yaml built from the brand", True)):
        c = b_sub.add_parser(name, help=text)
        if brand:
            c.add_argument("brand")
        if name == "dialogue":
            c.add_argument("step", choices=STEP_ORDER)
        if name == "strategy":
            c.add_argument("--draft", metavar="FILE", required=True,
                           help="YAML or JSON with audience, positioning, promise and proof (- for stdin)")
        if name == "voice":
            c.add_argument("--guide", metavar="FILE", required=True,
                           help="YAML or JSON with tone, use, avoid and examples (- for stdin)")
        if name in ("strategy", "voice"):
            c.add_argument("--brand", help="also list the changes that record it on this brand")
        if name == "names":
            c.add_argument("names", nargs="+", metavar="NAME")
        if name in ("colors", "type"):
            c.add_argument("--answers", metavar="FILE", help="YAML or JSON answers to the step's questions (- for stdin)")
        if name == "colors":
            c.add_argument("--count", type=int, default=3, metavar="N", help="how many palettes (default 3)")
        c.add_argument("--format", **fmt)


def _person_parsers(sub) -> None:
    rv = sub.add_parser("rival", help="add a rival or an example of its work (a person, at a terminal)")
    rv_sub = rv.add_subparsers(dest="rival_command", required=True)
    add = rv_sub.add_parser("add", help="add a rival")
    add.add_argument("brand")
    add.add_argument("rival", metavar="rival-id")
    add.add_argument("--name", required=True, help="the rival's name")
    add.add_argument("--lead-color", required=True, metavar="HEX", help="the rival's lead colour, such as #1D3F8F")
    add.add_argument("--site", metavar="URL", help="the rival's site (http or https)")
    ex = rv_sub.add_parser("example", help="add an example of a rival's real work")
    ex.add_argument("brand")
    ex.add_argument("rival", metavar="rival-id")
    what = ex.add_mutually_exclusive_group(required=True)
    what.add_argument("--file", metavar="F", help="an image or PDF to copy into the rival's folder")
    what.add_argument("--link", metavar="URL", help="a link to the work (http or https)")
    ex.add_argument("--kind", required=True, choices=get_args(ExampleKind))
    ex.add_argument("--source", required=True, metavar="URL", help="where you found it")
    ex.add_argument("--seen", required=True, metavar="YYYY-MM-DD", help="when you saw it there")
    lg = sub.add_parser("logo", help="add logo files and set their sizes (a person, at a terminal)")
    lg_sub = lg.add_subparsers(dest="logo_command", required=True)
    la = lg_sub.add_parser("add", help="add a logo version from an SVG or PNG file")
    la.add_argument("brand")
    la.add_argument("version", metavar="version-id")
    la.add_argument("--kind", required=True, choices=REQUIRED_LOGO_KINDS)
    la.add_argument("--file", required=True, metavar="F", help="the SVG or PNG file to copy in")
    la.add_argument("--colors", nargs="+", default=[], metavar="KEY", help="the brand colour keys it uses")
    la.add_argument("--background", metavar="KEY", help="the brand colour key it is shown on")
    ls = lg_sub.add_parser("size", help="set the minimum size and clear space")
    ls.add_argument("brand")
    ls.add_argument("--min-px", type=int, required=True, metavar="N", help="smallest width in pixels")
    ls.add_argument("--clear-space", type=float, required=True, metavar="F", help="clear space as a fraction of the height")
    pt = sub.add_parser("patterns", help="start patterns.yaml from the starter draft (a person, at a terminal)")
    pt_sub = pt.add_subparsers(dest="patterns_command", required=True)
    pt_sub.add_parser("start", help="write the starter patterns when the brand has none").add_argument("brand")
    bk = sub.add_parser("book", help="make the brand book: one HTML page of the approved brand")
    bk.add_argument("brand")
    bk.add_argument("--out", metavar="FILE", help="write it to FILE, outside the brands folder (default: print it)")
    bk.add_argument("--force", action="store_true", help="replace FILE if it exists")


# --- Phase 2: projects, submissions, decisions and exceptions (FR-P2-02 to FR-P2-21, BR-P2-01, BR-P2-07) -----------
# Reads and `submit` call service.py, the same functions the MCP tools call. The person commands - project new and
# change, the submission decisions and withdraw, exception add and end - need a terminal and the typed path, and only
# here call the store's person-only methods (FR-P2-14, ADR-023). `--as` is self-declared before logins (BR-P2-01).

MAX_FEEDBACK_BYTES = 80 * 1024   # a feedback file holds up to 20,000 characters (models.Feedback)


def _project_ref(text: str) -> tuple[str, str]:
    found = re.fullmatch(PROJECT_REF, text)
    if not found:
        raise BadInput(f"'{_safe(text)}' is not a project path; write it as brand/project, such as acme/spring")
    return found["brand"], found["project"]


def _submission_ref(text: str) -> tuple[str, str, str]:
    found = re.fullmatch(SUBMISSION_REF, text)
    if not found:
        raise BadInput(f"'{_safe(text)}' is not a submission path; write it as brand/project/s<n>, such as acme/spring/s1")
    return found["brand"], found["project"], found["submission"]


def _print(result: dict, args, lines: list[str]) -> None:
    """--format json prints the service result as the MCP tool returns it; md prints the lines, each made safe."""
    if getattr(args, "format", "md") == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print("\n".join(_safe(part) for line in lines for part in str(line).split("\n")))


def _project_md(p: dict) -> str:
    dates = "".join(f", {k} {p[k]}" for k in ("start", "due") if p.get(k))
    return (f"- {_m(p['id'])}: {_m(p['name'])} ({p['status']}, v{p['version']}{dates}), lead {_m(p['lead'])}, "
            f"team {', '.join(_m(t) for t in p['team']) or 'none'}")


def _summary_md(s: dict) -> str:
    checks_line = "code checks passed" if s["passed_code_checks"] else "code checks failed"
    return (f"- {_m(s['project'])}/{_m(s['id'])}: {s['state']}, pattern {_m(s['pattern'])}, by {_m(s['submitted_by'])}, "
            f"{s['revisions']} revision{'' if s['revisions'] == 1 else 's'}, {checks_line} ({_m(s['created'])})")


def _problems_md(result: dict) -> list[str]:
    return ["", "## Could not be read", *(f"- {_m(p)}" for p in result["problems"])] if result.get("problems") else []


def _exception_md(e: dict) -> str:
    pattern = f", pattern {_m(e['pattern'])}" if e.get("pattern") else ""
    line = (f"- {e['id']} {e['status']}: rule {_m(e['rule'])}{pattern}, owner {_m(e['owner'])}, until {e['until']}, "
            f"reason {_q(e['reason'])}")
    if e.get("ended"):
        line += f"; ended by {_m(e['ended']['ended_by'])}: {_q(e['ended']['reason'])}"
    return line + (f"; not applied: {_m(e['not_applied'])}" if e.get("not_applied") else "")


def _found_md(f: dict) -> str:
    """One code finding; an excepted one shows its exception, owner, expiry and reason (FR-P2-18)."""
    line = f"- {f['severity'].upper()} {_m(f['rule'])}: {_m(f['message'])}"
    if f["severity"] == "excepted":
        line += (f" (was {f['was']}; exception {f['exception']}, owner {_m(f['owner'])}, until {f['until']}: "
                 f"{_m(f['reason'])})")
    return line


def _refs_md(title: str, refs: list[dict]) -> list[str]:
    return ["", f"## {title}", *(f"- {_m(r['project'])}/{_m(r['submission'])}/{_m(r['revision'])} "
                                 f"({r['outcome']} {_m(r['date'])}): {_q(r['reason'])}" for r in refs)] if refs else []


def _revision_md(r: dict) -> list[str]:
    review_ = r["review"]
    lines = [f"### {r['id']} by {_m(r['submitted_by'])}, {_m(r['created'])}"]
    lines += [f"- file {_m(f['name'])} ({f['bytes']} bytes, sha256 {f['sha256']}): {_m(r['paths'].get(f['name'], ''))}"
              for f in r["files"]]
    if r.get("values"):
        v = r["values"]
        lines.append(f"- values: colours {', '.join(v.get('colors', [])) or 'none'}; fonts "
                     f"{', '.join(_m(x) for x in v.get('fonts', [])) or 'none'}; size {v.get('size') or 'none'}")
    if r.get("note"):
        lines.append(f"- note: {_q(r['note'])}")
    lines.append(f"- review of pattern {_m(review_['pattern'])}: code checks "
                 f"{'passed' if review_['passed_code_checks'] else 'failed'}")
    lines += [f"  {_found_md(f)}" for f in review_.get("code_findings", [])]
    if review_.get("for_people") or review_.get("judge_now"):
        lines.append(f"  - left to judge by looking at the work: {len(review_.get('judge_now', []))} rules for an AI or a "
                     f"person, {len(review_.get('for_people', []))} for a person (--format json lists them)")
    lines += [f"  - reference: {_m(x['project'])}/{_m(x['submission'])} ({x['outcome']}): {_q(x['reason'])}"
              for x in review_.get("references", []) + review_.get("discouraged", [])]
    return lines


def _decision_md(d: dict) -> list[str]:
    stale = " (decided on a stale review: --accept-stale)" if d.get("current") else ""
    lines = [f"- {d['revision']} {d['outcome']} by {_m(d['decided_by'])} ({d.get('decider_role') or 'no role recorded'}, "
             f"login {_m(d['login'])}) on {_m(d['date'])}{stale}", f"  reason: {_q(d['reason'])}"]
    return lines + ([f"  feedback: {_q(d['feedback'])}"] if d.get("feedback") else [])


def _submission_md(view: dict) -> list[str]:
    s = view["submission"]
    lines = [f"# {_m(s['brand'])}/{_m(s['project'])}/{s['id']}: {view['state']}",
             f"Pattern {_m(s['pattern'])}, submitted by {_m(s['submitted_by'])} on {_m(s['created'])}." +
             (f" Note: {_q(s['note'])}" if s.get("note") else ""), "", "## Revisions"]
    for r in view["revisions"]:
        lines += _revision_md(r)
    if view["changed_since_review"]:
        lines += ["", f"Changed since {view['latest']} was reviewed: {', '.join(view['changed_since_review'])}. A decision "
                      "now is stale: it needs --accept-stale, or a new revision with a new review."]
    lines += ["", "## Decisions", *([x for d in view["decisions"] for x in _decision_md(d)] or ["- none yet"])]
    return [*lines, "", f"Next: {view['next_step']}"]


def _made_md(result: dict) -> list[str]:
    s, r = result["submission"], result["revision"]
    head = [f"Submitted {_m(s['brand'])}/{_m(s['project'])}/{s['id']} {r['id']} ({result['state']}): "
            f"{', '.join(_m(f['name']) for f in r['files'])}, stored with its review.", ""]
    return [*head, _review_md(result["review"]), "", f"Next: {result['next_step']}"]


def _projects_read(store: Store, args) -> int:
    """The read commands: the same results as the MCP tools (BR-P0-02), Markdown or --format json."""
    c, who = args.command, getattr(args, "as_person", None)
    if c == "project" and args.project_command == "list":
        result = service.project_list(store, args.brand, who)
        lines = [f"# Projects of {_m(result['brand'])}", _about_md(result), "",
                 *([_project_md(p) for p in result["projects"]] or ["No projects" + (" you may see." if result["seen_as"] else " yet.")]),
                 *_problems_md(result)]
    elif c == "project" and args.project_command == "show":
        result = service.project_view(store, *_project_ref(args.project), who)
        p = result["project"]
        lines = [f"# Project {_m(result['brand'])}/{_m(p['id'])}", _about_md(result), "", _project_md(p)[2:]]
        lines += [f"- goal: {_m(p['goal'])}"] if p.get("goal") else []
        lines += [f"- channels: {', '.join(_m(x) for x in p['channels'])}"] if p["channels"] else []
        lines += ["", "## Patterns", *([f"- {_m(x['id'])}: {_m(x['name'])} ({x['source']}, {_m(x['holder'])})"
                                        for x in result["patterns"]] or ["- none"])]
        lines += ["", "## Exceptions", *([_exception_md(e) for e in result["exceptions"]] or ["- none"])]
        lines += ["", "## Submissions", *([_summary_md(s) for s in result["submissions"]] or ["- none"])]
        lines += ["", "## History", *(f"- v{h['version']} {h['action']} {', '.join(h.get('changed', []))} by "
                                       f"{_m(h['changed_by'])} on {_m(h['date'])}: {_q(h['reason'])}" for h in result["history"])]
        lines += _problems_md(result)
    elif c == "submissions":
        brand, _, project = args.target.partition("/")
        if project:
            brand, project = _project_ref(args.target)
        result = service.submission_list(store, brand, project or None, args.state, args.by, who)
        lines = [f"# Submissions of {_m(result['brand'])}" + (f"/{_m(project)}" if project else ""), _about_md(result), "",
                 *([_summary_md(s) for s in result["submissions"]] or ["No submissions."]), *_problems_md(result)]
    elif c == "submission":
        result = service.submission_view(store, *_submission_ref(args.submission), who, _cli_name())
        lines = _submission_md(result)
    else:  # exception list
        result = service.exception_list(store, *_project_ref(args.project), who)
        lines = [f"# Exceptions of {_m(result['brand'])}/{_m(result['project'])} (today {result['today']})",
                 *([_exception_md(e) for e in result["exceptions"]] or ["No exceptions."])]
    _print(result, args, lines)
    return 0


def _brief(store: Store, args) -> int:
    """The designer brief: Markdown (or json) on screen, or one offline HTML page with --out, written only where
    `brandos book --out` may write (FR-P2-04)."""
    brand, project = _project_ref(args.project)
    if not args.out:
        result = service.brief_view(store, brand, project, args.as_person)
        _print(result, args, [result["brief"]])
        return 0
    try:
        target = _book_target(store, args.out, args.force, "brief")
    except BrandError as e:
        print(f"Error: {_safe(e)}", file=sys.stderr)
        return EXIT_ERROR
    page = service.brief_page(store, brand, project, args.as_person)
    if _target_changed(args.out, target):
        return EXIT_ERROR
    with open(target, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Wrote the brief for {brand}/{project} to {_safe(args.out)}. Open it in a browser; print it to make a PDF.")
    return 0


def _submit(store: Store, args) -> int:
    """`brandos submit`: no terminal needed, so an agent may run it, as submit_work (FR-P2-06 to FR-P2-08)."""
    brand, project = _project_ref(args.project)
    values = _read_answers(args.values, SubmittedValues, "values") if args.values else None
    result = service.submission_made(store, brand, project, args.files, args.pattern, args.by, values, args.note,
                                     args.revise, _cli_name())
    _print(result, args, _made_md(result))
    return 0


def _feedback(path: str | None) -> str | None:
    """A request-changes feedback file: a regular file of plain text, read whole (models.Feedback limits it)."""
    if path is None:
        return None
    source = Path(path)
    if not source.is_file():
        raise BadInput(f"feedback {path} is not a regular file")
    if source.stat().st_size > MAX_FEEDBACK_BYTES:
        raise BadInput(f"feedback {path} is larger than {MAX_FEEDBACK_BYTES // 1024} KB; it holds up to 20,000 characters")
    try:
        text = source.read_text(encoding="utf-8").strip()
    except UnicodeDecodeError:
        raise BadInput(f"feedback {path} is not UTF-8 text") from None
    if not text:
        raise BadInput(f"feedback {path} is empty")
    return text


DECISION_VERBS = {"approve": "approve", "request-changes": "ask for changes on", "reject": "reject", "withdraw": "withdraw"}
DECISION_DONE = {"approved": "Approved and recorded; it is now an approved reference for later reviews.",
                 "rejected": "Rejected and recorded; it is now listed as discouraged work in later reviews.",
                 "changes-requested": "Changes requested and recorded; the submitter may add a revision.",
                 "withdrawn": "Withdrawn and recorded."}


def _decide(store: Store, args) -> list[str] | None:
    """A decision or a withdrawal (FR-P2-11 to FR-P2-13): show the latest revision, its files and review, and ask
    for that revision's full path, brand/project/s<n>/r<k>, typed in full. The kernel decides only on the latest
    revision, so a revision added after the person looked is never decided (ADR-017)."""
    brand, project, submission = _submission_ref(args.submission)
    action = args.submission_command
    feedback = _feedback(getattr(args, "feedback", None))
    view = service.submission_view(store, brand, project, submission, None, _cli_name())
    latest = view["revisions"][-1]
    shown = f"{brand}/{project}/{submission}/{latest['id']}"
    print(f"{_safe(shown)}: {view['state']}, pattern {_safe(view['submission']['pattern'])}, "
          f"{len(view['revisions'])} revision{'' if len(view['revisions']) == 1 else 's'}")
    for line in _revision_md(latest):
        print(_safe(line))
    if view["changed_since_review"] and action != "withdraw":
        print(f"WARNING: changed since {latest['id']} was reviewed: {', '.join(view['changed_since_review'])}." +
              (" Deciding with --accept-stale records both." if args.accept_stale else
               " Brand OS will refuse unless you add --accept-stale."))
    print(f"Decision: {action} as {_safe(args.as_person)}\nReason:   {_q(args.reason)}")
    if feedback:
        print(f"Feedback: {_q(feedback)}")
    try:
        typed = input(f"Type {shown} to {DECISION_VERBS[action]} it: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None
    if typed != shown or not re.fullmatch(REVISION_REF, typed):
        return None
    d = store.decide_submission(brand, project, submission, typed, action, args.as_person, _who(), args.reason,
                                feedback, getattr(args, "accept_stale", False))
    return [f"{shown}: {DECISION_DONE[d.outcome]}"]


def _project_new(store: Store, args) -> list[str] | None:
    """FR-P2-02: show the project, then ask for brand/project typed in full."""
    try:
        made = Project(schema_version=1, id=args.project, name=args.name, goal=args.goal, channels=args.channel or [],
                       lead=args.lead, team=args.assign or [], start=args.start, due=args.due, version=1)
    except ValidationError as e:
        raise BadInput(f"project: {errors_text(e)}") from None
    core = store.core(args.brand)
    path = f"{args.brand}/{made.id}"
    shown = [f"New project {path} in {core.name}:", f"  name      {_q(made.name)}",
             f"  goal      {_q(made.goal) if made.goal else '(none)'}",
             f"  channels  {', '.join(made.channels) or '(none: every brand pattern applies)'}",
             f"  lead      {made.lead}", f"  team      {', '.join(made.team) or '(none)'}",
             f"  dates     start {made.start or '-'}, due {made.due or '-'}",
             f"  by        {args.as_person}", f"  reason    {_q(args.reason)}"]
    if not _typed(shown, path, "create it"):
        return None
    store.new_project(args.brand, made, args.as_person, _who(), args.reason)
    return [f"Created project {path} (version 1).", f"Brief for the designers: {_cli_name()} project brief {path}"]


def _changes(current: Project, args) -> dict:
    """The fields `project change` sets (models.ProjectField); --assign and --unassign edit the team."""
    update = {k: v for k, v in (("name", args.name), ("goal", args.goal), ("lead", args.lead), ("start", args.start),
                                ("due", args.due), ("status", args.status)) if v is not None}
    if args.channel:
        update["channels"] = list(dict.fromkeys(args.channel))
    if args.assign or args.unassign:
        if missing := [p for p in args.unassign or [] if p not in current.team]:
            raise BadInput(f"not on the team of {current.id}: {', '.join(missing)}; team: {', '.join(current.team) or 'none'}")
        team = [p for p in current.team if p not in (args.unassign or [])]
        update["team"] = team + [p for p in dict.fromkeys(args.assign or []) if p not in team]
    if not update:
        raise BadInput("say what to change: --name, --goal, --channel, --lead, --assign, --unassign, --start, --due "
                       "or --status")
    return update


def _project_change(store: Store, args) -> list[str] | None:
    """FR-P2-05: show each field from and to, then ask for brand/project typed in full."""
    brand, project = _project_ref(args.project)
    current = store.project(brand, project)
    update = _changes(current, args)
    shown = [f"Change project {brand}/{project} (version {current.version}):"]
    for key, value in update.items():
        old = getattr(current, key)
        shown.append(f"  {key:9} {_shown_field(old)} -> {_shown_field(value)}")
    shown += [f"  by        {args.as_person}", f"  reason    {_q(args.reason)}"]
    if not _typed(shown, f"{brand}/{project}", "change it"):
        return None
    changed = store.change_project(brand, project, update, args.as_person, _who(), args.reason)
    return [f"Changed {brand}/{project}; it is now version {changed.version}. Open submissions reviewed before this "
            "change need --accept-stale or a new revision."]


def _shown_field(value) -> str:
    if isinstance(value, list):
        return ", ".join(value) or "(none)"
    return "(none)" if value is None else _q(value)


def _exception_add(store: Store, args) -> list[str] | None:
    """FR-P2-17, FR-P2-19: show the rule and the exception, then ask for brand/project typed in full."""
    brand, project = _project_ref(args.project)
    store.project(brand, project)
    rule = next((r for r in store.rules() if r.id == args.rule), None)
    level = f"{rule.level}: {rule.rule}" if rule else "not a loaded rule"
    shown = [f"Add an exception to {brand}/{project}:", f"  rule      {_safe(args.rule)} ({_safe(level)})",
             f"  pattern   {args.pattern or '(every pattern)'}", f"  owner     {args.owner}",
             f"  until     {args.until} (it ends after that day)", f"  reason    {_q(args.reason)}",
             f"  by        {args.as_person}",
             "  The finding stays in every review, marked excepted with this owner, reason and date."]
    if not _typed(shown, f"{brand}/{project}", "add it"):
        return None
    e = store.add_exception(brand, project, args.rule, args.owner, args.reason, args.until, args.pattern,
                            args.as_person, _who())
    return [f"Added exception {e.id} to {brand}/{project}, until {e.until}."]


def _exception_end(store: Store, args) -> list[str] | None:
    """FR-P2-17: show the exception, then ask for brand/project typed in full."""
    brand, project = _project_ref(args.project)
    listed = service.exception_list(store, brand, project)["exceptions"]
    found = next((e for e in listed if e["id"] == args.exception and e["status"] != "duplicate"), None)
    if found is None:
        raise BrandError(f"no exception '{args.exception}' in {brand}/{project}; exceptions: "
                         f"{', '.join(e['id'] for e in listed) or 'none'}")
    shown = [f"End exception {args.exception} of {brand}/{project}:", f"  {_exception_md(found)[2:]}",
             f"  by        {args.as_person}", f"  reason    {_q(args.reason)}"]
    if not _typed(shown, f"{brand}/{project}", f"end {args.exception}"):
        return None
    store.end_exception(brand, project, args.exception, args.as_person, _who(), args.reason)
    return [f"Ended exception {args.exception} of {brand}/{project}."]


def _typed(lines: list[str], expected: str, what: str) -> bool:
    for line in lines:
        print(_safe(line))
    return _confirm(f"Type {expected} to {what}: ", expected)


def _person_project_command(args):
    """The person-only command `args` names, or None for a read or `submit`."""
    if args.command == "project" and args.project_command in ("new", "change"):
        return _project_new if args.project_command == "new" else _project_change
    if args.command == "submission" and args.submission_command != "show":
        return _decide
    if args.command == "exception" and args.exception_command in ("add", "end"):
        return _exception_add if args.exception_command == "add" else _exception_end
    return None


def _projects(store: Store, args) -> int:
    """Every Phase 2 command. A person command needs a terminal (exit 2 without one) and the typed path; anything
    else typed changes nothing (exit 1). Bad input exits 2 before anything is asked."""
    person = _person_project_command(args)
    try:
        if person is None:
            if args.command == "submit":
                return _submit(store, args)
            if args.command == "project" and args.project_command == "brief":
                return _brief(store, args)
            return _projects_read(store, args)
        if not sys.stdin.isatty():
            name = " ".join(x for x in (args.command, getattr(args, f"{args.command}_command", "")) if x)
            print(f"'{name}' is a person's decision, so it needs a person at a terminal.", file=sys.stderr)
            return EXIT_ERROR
        done = person(store, args)
    except (BadInput, ValidationError) as e:
        print(f"Error: {_safe(errors_text(e) if isinstance(e, ValidationError) else e)}", file=sys.stderr)
        return EXIT_ERROR
    if done is None:
        print("Nothing changed.")
        return EXIT_FAILED
    for line in done:
        print(_safe(line))
    return 0


def _validate_projects(store: Store, brand: str) -> int:
    """FR-P2-20: the brand's projects, submissions, memory and exceptions. 1 when any finding is an error."""
    try:
        findings = service.project_findings(store, brand)
    except (ValueError, OSError) as e:
        print(f"  ERROR   projects: {_safe(e)}")
        return 1
    if not findings and not store.projects(brand):
        return 0
    print("Project checks:")
    if findings:
        _show(findings)
    else:
        print("  Every project record checks out.")
    return int(any(f.severity == "error" for f in findings))


def _records_current(store: Store, brand: str | None) -> int:
    """FR-P2-21: every Phase 2 file is read with its schema (schema_version 1, the only version so far) and listed as
    current; one this program cannot read is an error. Each project, and the memory, is read on its own, so one bad
    file stops nothing else being listed. Nothing is rewritten."""
    problems = 0
    for b in [brand] if brand is not None else store.brands():
        try:
            projects = store.projects(b)
        except (ValueError, OSError) as e:
            projects, problems = [], problems + 1
            print(f"ERROR   {b}: {_safe(e)}")
        for project in projects:
            try:
                print(_project_current(store, b, project))
            except (ValueError, OSError) as e:
                problems += 1
                print(f"ERROR   {b}/{project}: {_safe(e)}")
        try:
            if store.memory(b):
                print(f"Current (schema_version 1): {b} memory/index.yaml")
        except (ValueError, OSError) as e:
            problems += 1
            print(f"ERROR   {b} memory/index.yaml: {_safe(e)}")
    return problems


def _project_current(store: Store, brand: str, project: str) -> str:
    """Read every file of one project with its schema; the line saying they are current."""
    store.project(brand, project)
    store.project_history(brand, project)
    store.project_patterns(brand, project)
    store.exception_log(brand, project)
    submissions = revisions = 0
    for s in store.submissions(brand, project):
        submissions += 1
        revisions += len(store.revisions(brand, project, s.id))
        store.submission_decisions(brand, project, s.id)
    return (f"Current (schema_version 1): {brand}/{project} project, history, patterns and exceptions; "
            f"{submissions} submissions with {revisions} revisions and their decisions")


def _projects_parsers(sub) -> None:
    fmt = {"choices": ("md", "json"), "default": "md", "help": "md for people (default), json for tools"}
    see = {"dest": "as_person", "metavar": "P", "help": f"show only what person P may see (default: ${service.AS_ENV})"}
    who = {"dest": "as_person", "metavar": "P", "required": True, "help": "your person id in company.yaml"}
    pj = sub.add_parser("project", help="projects under a brand: new, list, show, brief, change")
    pj_sub = pj.add_subparsers(dest="project_command", required=True)
    new = pj_sub.add_parser("new", help="create a project (a person, at a terminal)")
    new.add_argument("brand")
    new.add_argument("project", metavar="project-id")
    new.add_argument("--name", required=True, help="the project's name")
    new.add_argument("--lead", required=True, metavar="P", help="the lead's person id")
    new.add_argument("--assign", action="append", metavar="P", help="a team member's person id (repeat for more)")
    new.add_argument("--goal", help="what the project is for")
    new.add_argument("--channel", action="append", metavar="C", help="a pattern channel id, such as instagram (repeat)")
    new.add_argument("--start", metavar="YYYY-MM-DD")
    new.add_argument("--due", metavar="YYYY-MM-DD")
    new.add_argument("--reason", default="a new project", help="why, for the project's history")
    new.add_argument("--as", **who)
    ls = pj_sub.add_parser("list", help="the brand's projects")
    ls.add_argument("brand")
    for name, text in (("show", "one project: record, patterns, exceptions, submissions, history"),
                       ("brief", "the designer brief (Markdown; one HTML page with --out)")):
        c = pj_sub.add_parser(name, help=text)
        c.add_argument("project", metavar="brand/project")
        if name == "brief":
            c.add_argument("--out", metavar="FILE", help="write it as HTML to FILE, outside the brands folder")
            c.add_argument("--force", action="store_true", help="replace FILE if it exists")
    for c in (ls, pj_sub.choices["show"], pj_sub.choices["brief"]):
        c.add_argument("--as", **see)
        c.add_argument("--format", **fmt)
    ch = pj_sub.add_parser("change", help="change a project's name, goal, people, dates or status (a person)")
    ch.add_argument("project", metavar="brand/project")
    ch.add_argument("--as", **who)
    ch.add_argument("--reason", required=True, help="why, for the project's history")
    ch.add_argument("--name")
    ch.add_argument("--goal")
    ch.add_argument("--channel", action="append", metavar="C", help="the channel list becomes these (repeat)")
    ch.add_argument("--lead", metavar="P")
    ch.add_argument("--assign", action="append", metavar="P", help="add a team member (repeat)")
    ch.add_argument("--unassign", action="append", metavar="P", help="remove a team member (repeat)")
    ch.add_argument("--start", metavar="YYYY-MM-DD")
    ch.add_argument("--due", metavar="YYYY-MM-DD")
    ch.add_argument("--status", choices=get_args(ProjectStatus))
    sm = sub.add_parser("submit", help="submit design work to a project, reviewed and stored as s<n> or a revision")
    sm.add_argument("project", metavar="brand/project")
    sm.add_argument("files", nargs="+", metavar="FILE", help="svg, png, jpg, jpeg, pdf or webp, plain lower-case names")
    sm.add_argument("--pattern", metavar="ID", help="the pattern the work follows (a revision keeps its submission's)")
    sm.add_argument("--by", required=True, metavar="P", help="who made it: the project's lead or a team member")
    sm.add_argument("--values", metavar="FILE", help="YAML or JSON of colors, pairs, fonts and size read from the design")
    sm.add_argument("--note", help="a line for the person who decides")
    sm.add_argument("--revise", metavar="s<n>", help="add a revision to this open or changes-requested submission")
    sm.add_argument("--format", **fmt)
    ss = sub.add_parser("submissions", help="list submissions of a brand or one project")
    ss.add_argument("target", metavar="brand[/project]")
    ss.add_argument("--state", choices=STATES)
    ss.add_argument("--by", metavar="P", help="only work this person made")
    ss.add_argument("--as", **see)
    ss.add_argument("--format", **fmt)
    sb = sub.add_parser("submission", help="show a submission, or decide on it (a person, at a terminal)")
    sb_sub = sb.add_subparsers(dest="submission_command", required=True)
    show = sb_sub.add_parser("show", help="every revision, its review and every decision")
    show.add_argument("submission", metavar="brand/project/s<n>")
    show.add_argument("--as", **see)
    show.add_argument("--format", **fmt)
    for name, text in (("approve", "approve the latest revision"), ("request-changes", "ask for changes"),
                       ("reject", "reject the latest revision"), ("withdraw", "withdraw it (its submitter or the lead)")):
        c = sb_sub.add_parser(name, help=text)
        c.add_argument("submission", metavar="brand/project/s<n>")
        c.add_argument("--as", **who)
        c.add_argument("--reason", required=True, help="why; stored word for word")
        if name == "request-changes":
            c.add_argument("--feedback", metavar="F", help="a text file of feedback, stored with the decision")
        if name != "withdraw":
            c.add_argument("--accept-stale", action="store_true",
                           help="decide although the brand, patterns or project changed since the review")
    ex = sub.add_parser("exception", help="a project's exceptions to a rule: add, end (a person) and list")
    ex_sub = ex.add_subparsers(dest="exception_command", required=True)
    add = ex_sub.add_parser("add", help="let a warning-level rule be excepted in this project until a date")
    add.add_argument("project", metavar="brand/project")
    add.add_argument("--rule", required=True, metavar="ID")
    add.add_argument("--owner", required=True, metavar="P", help="who answers for it")
    add.add_argument("--as", **who)
    add.add_argument("--reason", required=True)
    add.add_argument("--until", required=True, metavar="YYYY-MM-DD", help="the last day it applies, at most 365 days ahead")
    add.add_argument("--pattern", metavar="ID", help="only reviews of this pattern")
    end = ex_sub.add_parser("end", help="end an exception before its date")
    end.add_argument("project", metavar="brand/project")
    end.add_argument("exception", metavar="e<n>")
    end.add_argument("--as", **who)
    end.add_argument("--reason", required=True)
    el = ex_sub.add_parser("list", help="the project's exceptions and their status")
    el.add_argument("project", metavar="brand/project")
    el.add_argument("--as", **see)
    el.add_argument("--format", **fmt)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brandos", description="Review and approve brand changes", epilog=EXIT_CODES,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("proposals", "list open proposals"),
                       ("approve", "review and approve a proposal"), ("reject", "reject a proposal"),
                       ("history", "list saved versions"), ("rollback", "restore a saved version as a new version")):
        cmd = sub.add_parser(name, help=text)
        cmd.add_argument("brand")
        if name in ("approve", "reject"):
            cmd.add_argument("proposal")
        if name == "rollback":
            cmd.add_argument("version")
    sub.add_parser("art", help="answer the art questions and see suggested art forms")
    st = sub.add_parser("studio", help="see and decide on multi-agent studio runs")
    st_sub = st.add_subparsers(dest="studio_command", required=True)
    st_sub.add_parser("list", help="list runs")
    for name, text in (("status", "tasks, disagreements and cost of a run"), ("report", "the run's report"),
                       ("decide", "decide an item that needs a person")):
        c = st_sub.add_parser(name, help=text)
        c.add_argument("run")
        if name == "report":
            c.add_argument("--html", metavar="FILE", help="also write the dashboard as an HTML file")
        if name == "decide":
            c.add_argument("item", help="a disagreement id marked needs_human")
    new = sub.add_parser("new", help="start a new brand in .brand-os/brands (or BRANDOS_BRANDS)")
    new.add_argument("brand")
    new.add_argument("name")
    for name, text in (("validate", "check brandos.toml, company.yaml and every brand, or one brand's files"),
                       ("migrate", "upgrade old brand files and company.yaml to this version's format")):
        cmd = sub.add_parser(name, help=text)
        cmd.add_argument("brand", nargs="?", help="only this brand (default: every brand and the company files)")
    init = sub.add_parser("init", help="start a company brand repo in this empty folder")
    init.add_argument("brand", help="the first brand's id, such as acme")
    init.add_argument("--name", help="the company's and brand's name (default: from the id)")
    brand = sub.add_parser("brand", help="add a brand to this company repo")
    brand_sub = brand.add_subparsers(dest="brand_command", required=True)
    brand_new = brand_sub.add_parser("new", help="add a brand, or a sub-brand with --extends")
    brand_new.add_argument("brand")
    brand_new.add_argument("--extends", metavar="PARENT", help="make a sub-brand that uses every value of PARENT")
    brand_new.add_argument("--name", help="the brand's name (default: from the id)")
    rv = sub.add_parser("review", help="check values read from a design and list the rules to judge", epilog=EXIT_CODES,
                        formatter_class=argparse.RawDescriptionHelpFormatter)
    rv.add_argument("brand")
    rv.add_argument("--pattern", metavar="ID", help="the pattern the work follows")
    rv.add_argument("--colors", nargs="+", default=[], metavar="HEX", help="colors read from the design")
    rv.add_argument("--fonts", nargs="+", default=[], metavar="NAME", help="fonts read from the design")
    rv.add_argument("--pairs", nargs="+", default=[], metavar="FG:BG[:use]",
                    help="text and background colors, such as #1F5C4A:#FAF6EE:text (use: text, large_text or ui)")
    rv.add_argument("--size", metavar="WxH", help="the size in pixels, such as 1080x1080")
    rv.add_argument("--engine", choices=ENGINES, help="the kind of work, to choose the rules (default: the pattern's)")
    rv.add_argument("--stage", choices=STAGES, help="the stage, to choose the rules (default: express and launch)")
    rv.add_argument("--format", choices=("md", "json"), default="md", help="md for people (default), json for tools")
    rv.add_argument("--project", metavar="ID", help="review inside this project: its patterns, exceptions and references")
    rv.add_argument("--as", dest="as_person", metavar="P", help="limit the references to what person P may see")
    _builder_parser(sub)
    _person_parsers(sub)
    _projects_parsers(sub)
    args = parser.parse_args(argv)

    try:
        if args.command == "new":
            if root := find_company_root():  # `new` is for one project's .brand-os/brands, never a company repo
                raise BrandError(f"this is the company repo at {root}; add a brand here with: "
                                 f"{_cli_name()} brand new {args.brand}")
            store = Store(brands=None if (os.environ.get("BRANDOS_BRANDS") or os.environ.get("BRANDOS_PROJECT"))
                          else LOCAL.resolve())
            path = store.new(args.brand, args.name)
            print(f"Created {path}\nIt holds the sample's invented values. Replace every value and reason, "
                  f"then run: {_cli_name()} validate {args.brand}")
            return 0
        if args.command == "init":
            target = Path.cwd()
            name = args.name or scaffold.default_name(args.brand)
            made = scaffold.init(target, args.brand, name)
            print(f"Created a brand repo for {_safe(name)} in {target}:")
            for path in made:
                print(f"  {path.relative_to(target).as_posix()}")
            print(f"Next: fill in company.yaml, replace the sample values in brands/{args.brand}/core.yaml, "
                  f"then run: {_cli_name()} validate")
            return 0

        store = Store()
        if args.command == "brand":
            path = scaffold.new_brand(store, args.brand, args.name or scaffold.default_name(args.brand), args.extends)
            what = f"It uses every value of {args.extends} and holds only what differs." if args.extends else \
                "It holds the sample's invented values. Replace every value and reason."
            print(f"Created {path}\n{what} Then run: {_cli_name()} validate {args.brand}")
            return 0
        if args.command == "review":
            return _review(store, args)
        if args.command == "migrate":
            return _migrate(store, args.brand)
        if args.command == "art":
            return _art(store)
        if args.command == "studio":
            return _studio(store, args)
        if args.command == "validate":
            return _validate(store, args.brand)
        if args.command == "builder":
            return _builder(store, args)
        if args.command in PERSON_COMMANDS:
            return _person(store, args)
        if args.command == "book":
            return _book(store, args)
        if args.command in ("project", "submit", "submissions", "submission", "exception"):
            return _projects(store, args)
        if args.command == "proposals":
            for p in store.proposals(args.brand):
                print(f"{p.id}  {_safe(p.path)}: {_q(p.old_value)} -> {_q(p.new_value)}  reason: {_q(p.reason)}")
            return 0
        if args.command == "history":
            print("Saved versions: " + (", ".join(store.history(args.brand)) or "none"))
            return 0

        if not sys.stdin.isatty():
            print(f"'{args.command}' needs a person at a terminal.", file=sys.stderr)
            return 2

        if args.command == "reject":
            p = store._open(args.brand, args.proposal)
            if isinstance(p, ChangeSet):
                print(p.id)
                _show_change_set(p, store.core(args.brand))
                print(f"Reason: {_q(p.reason)}")
            else:
                print(f"{p.id}  {_safe(p.path)}: {_q(p.old_value)} -> {_q(p.new_value)}\nReason: {_q(p.reason)}")
            if not _confirm(f"Type {p.id} to reject it: ", p.id):
                print("Nothing changed.")
                return 1
            store.reject(args.brand, p.id, _who())
            print("Rejected and recorded.")
            return 0

        if args.command == "rollback":
            current, target, findings = store.rollback_preview(args.brand, args.version)
            print(f"Restore the saved version {args.version} of {_safe(current.name)}, replacing v{current.version}.")
            print(f"It becomes v{target.version}. Open proposals made before now will need to be made again.\nChecks:")
            _show(findings)
            if not _confirm(f"Type {args.version} to restore it: ", args.version):
                print("Nothing changed.")
                return 1
            try:
                reason = input("Why (one line): ").strip() or "restored by a person"
            except (EOFError, KeyboardInterrupt):
                print("\nNothing changed.")
                return 1
            core = store.rollback(args.brand, args.version, _who(), reason)
            print(f"Restored. {_safe(core.name)} is now v{core.version}.")
            return 0

        p, changed, status, findings = store.preview(args.brand, args.proposal)
        if warning := store.edited_by_hand(args.brand):
            print(f"WARNING: {warning}. The edited file will be saved in history as the previous version.")
        if isinstance(p, ChangeSet):
            _show_change_set(p, store.core(args.brand))
        else:
            print(f"Change:   {_safe(p.path)} ({status})\n  from    {_q(p.old_value)}\n  to      {_q(p.new_value)}")
        print(f"Reason:   {_q(p.reason)}")
        label = "Evidence for the whole set (a locked change needs its own, above)" if isinstance(p, ChangeSet) else "Evidence"
        print(f"{label}: {'; '.join(_q(e) for e in p.evidence) or 'none'}")
        print(f"From:     {_q(p.proposed_by)} (as the agent stated it)\nVersion:  {changed.version}\nChecks:")
        _show(findings)
        if not _confirm(f"Type {p.id} to approve it: ", p.id):
            print("Nothing changed.")
            return 1
        core = store.approve(args.brand, p.id, _who())
        print(f"Approved. {_safe(core.name)} is now v{core.version}.")
        return 0
    except (BrandError, ValueError, OSError) as e:
        print(f"Error: {_safe(e)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
