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
    Pair,
    Patterns,
    Rival,
    RivalExample,
    Rule,
)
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
     approve, reject, rollback, art, studio decide, rival, logo and patterns exit 2 without a person at a
     terminal."""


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
    lines += [f"- {f['severity'].upper()} {m(f['rule'])}: {m(f['message'])}" for f in result["code_findings"]]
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


def _review(store: Store, args) -> int:
    """The same result as MCP review_design for the same input (BR-P0-02, FR-P0-13). Exit 1 when a code check found
    an error, 2 when the input or the brand cannot be reviewed."""
    try:
        result = review(store, args.brand, pattern=args.pattern, colors=args.colors, pairs=_pairs(args.pairs),
                        fonts=args.fonts, size=args.size, engine=args.engine, stage=args.stage)
    except (ValueError, OSError) as e:  # BrandError is a ValueError
        print(f"Error: {_safe(e)}", file=sys.stderr)
        return EXIT_ERROR
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.format == "json" else _review_md(result))
    return EXIT_FAILED if not result["passed_code_checks"] else 0


def _migrate(store: Store, brand: str | None) -> int:
    changed = store.migrate(brand)
    for path in changed:
        print(f"Upgraded {path}; the old file is kept in history/")
    if not changed:
        print("Every file is current; nothing changed.")
    return 0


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


def _book_target(store: Store, out: str, force: bool) -> Path:
    """Where `brandos book --out` may write: never inside a brands folder (the one in use, or the company repo's),
    never through a link, never over a folder, and over an existing file only with --force."""
    target = Path(out)
    if target.is_symlink():
        raise BrandError(f"{out} is a link; give a plain file path")
    if target.is_dir():
        raise BrandError(f"{out} is a folder; give a file path, such as {Path(out) / 'brand-book.html'}")
    where = target.resolve()
    folders = [store.brands_dir, *([store.company_root / "brands"] if store.company_root else [])]
    for folder in folders:
        if where.is_relative_to(folder.resolve()):
            raise BrandError(f"{out} is inside the brands folder {folder}; write the book somewhere else")
    if target.exists() and not force:
        raise BrandError(f"{out} already exists; add --force to replace it")
    if not where.parent.is_dir():
        raise BrandError(f"{where.parent} is not a folder")
    return where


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
    if Path(args.out).is_symlink() or target.is_symlink():
        print(f"Error: {_safe(args.out)} is a link; give a plain file path", file=sys.stderr)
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
    _builder_parser(sub)
    _person_parsers(sub)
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
