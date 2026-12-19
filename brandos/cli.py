"""Commands for people. Approving, rejecting and rolling back only happen here.

The other commands call the same core functions as every connector (BR-P0-02): review() for a design review,
the store for brand files (BR-P0-04) and scaffold.py for a new company repo. Never import brandos.adapters or
brandos.server here: without the mcp extra, importing them exits the process.
"""
import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from typing import get_args

from pydantic import ValidationError

from . import scaffold
from .art import Answers, suggest
from .checks import check_core
from .layout import find_company_root
from .models import ChangeSet, Competitor, Config, Engine, Item, Pair, Rule
from .review import review
from .service import design_pairs
from .store import LOCAL, BrandError, Store, errors_text
from .studio import Studio
from .studio.dashboard import render


EXIT_FAILED = 1  # a check failed: review found a code error, or validate found an invalid file, setting or palette
EXIT_ERROR = 2   # bad input or a Brand OS error in review; a usage error; a command that needs a terminal
ENGINES = get_args(Engine)
STAGES = get_args(get_args(Rule.model_fields["stages"].annotation)[0])  # the stages review_design accepts
EXIT_CODES = """exit codes:
  0  done; every check passed
  1  a check failed: review found a code-check error; validate found an invalid brand file, setting or palette.
     Other commands also exit 1 when they refuse or stop (nothing changed).
  2  usage error or bad input; review also exits 2 for a Brand OS error (unknown brand, bad pair, bad settings).
     approve, reject, rollback, art and studio decide exit 2 without a person at a terminal."""


def _safe(value) -> str:
    """Show text so it cannot move the cursor or hide anything: control characters become visible escapes."""
    text = str(value)
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)


def _q(value) -> str:
    return f"\"{_safe(value)}\""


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


def _show_change_set(p: ChangeSet) -> None:
    """Every change of a set, before a person types its id: op, path, old and new (ADR-008; interim screen until
    lane E's, CR-7 Amendment 1)."""
    print(f"Change set: {len(p.changes)} change{'' if len(p.changes) == 1 else 's'}, approved or rejected together")
    for c in p.changes:
        new = "(removed)" if c.op == "remove" else _shown(c.item if c.op == "add" else c.value)
        print(f"  {c.op:7} {_safe(c.path)}\n    from  {_shown(getattr(c, 'old', None))}\n    to    {new}")
        if getattr(c, "evidence", None):
            print(f"    evidence: {'; '.join(_q(e) for e in c.evidence)}")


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
    if config is None:
        print("Palette checks: not run, because the company settings did not load.")
        return problems + 1
    findings = check_core(core, config)
    print("Palette checks:")
    _show(findings)
    return problems + any(f.severity == "error" for f in findings)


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
    return design_pairs(pairs)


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
            _show_change_set(p)
        else:
            print(f"Change:   {_safe(p.path)} ({status})\n  from    {_q(p.old_value)}\n  to      {_q(p.new_value)}")
        print(f"Reason:   {_q(p.reason)}")
        print(f"Evidence: {'; '.join(_q(e) for e in p.evidence) or 'none'}")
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
