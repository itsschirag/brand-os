"""Commands for people. Approving, rejecting and rolling back only happen here."""
import argparse
import getpass
import os
import sys

from pydantic import ValidationError

from .art import Answers, suggest
from .checks import check_core
from .store import LOCAL, BrandError, Store, errors_text
from .studio import Studio
from .studio.dashboard import render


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


def _validate(store: Store, brand: str) -> int:
    print(f"Brands folder: {store.brands_dir}")
    problems = 0
    core = store.core(brand)
    print(f"{_safe(core.name)} v{core.version}: core.yaml is valid")
    for label, load in (("rules", lambda: f"{len(store.rules())} rules and {len(store.conflicts())} conflicts loaded"),
                        ("art", lambda: _art_summary(store)),
                        ("decisions", lambda: f"{len(store.decisions(brand))} decisions recorded"),
                        ("proposals", lambda: f"{len(store.proposals(brand, None))} proposals on file"),
                        ("patterns", lambda: _patterns_summary(store, brand))):
        try:
            print(f"  {label}: {load()}")
        except (ValueError, OSError) as e:
            problems += 1
            print(f"  ERROR   {label}: {_safe(e)}")
    if warning := store.edited_by_hand(brand):
        print(f"  WARNING {warning}")
    findings = check_core(core)
    print("Palette checks:")
    _show(findings)
    return int(problems > 0 or any(f.severity == "error" for f in findings))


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
    parser = argparse.ArgumentParser(prog="brandos", description="Review and approve brand changes")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("validate", "check every file of a brand"), ("proposals", "list open proposals"),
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
    args = parser.parse_args(argv)

    try:
        if args.command == "new":
            store = Store(brands=None if (os.environ.get("BRANDOS_BRANDS") or os.environ.get("BRANDOS_PROJECT"))
                          else LOCAL.resolve())
            path = store.new(args.brand, args.name)
            print(f"Created {path}\nIt holds the sample's invented values. Replace every value and reason, "
                  f"then run: {_cli_name()} validate {args.brand}")
            return 0

        store = Store()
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
