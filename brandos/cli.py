"""Commands for people. Approving and rejecting only happen here."""
import argparse
import getpass
import sys

from pydantic import ValidationError

from .art import Answers, suggest
from .checks import check_core
from .store import Store


def _show(findings) -> None:
    for f in findings:
        print(f"  {f.severity.upper():7} {f.rule}: {f.message}")
    if not findings:
        print("  All code checks passed.")


def _art(store: Store) -> int:
    """Ask the art dialogue at the terminal and print ranked suggestions."""
    if not sys.stdin.isatty():
        print("'art' asks questions, so it needs a person at a terminal.", file=sys.stderr)
        return 2
    catalog, dialogue = store.art()
    answers: dict = {}
    for q in dialogue.questions:
        print(f"\n{q.ask}\n  ({q.why})")
        for key, text in q.options.items():
            print(f"  {key:13} {text}")
        while True:
            raw = [v.strip() for v in input("> ").replace(",", " ").split() if v.strip() and v.strip() != "none"]
            value = raw if (q.free or (q.multi or 1) > 1) else (raw[0] if raw else None)
            try:
                Answers(**{**answers, q.id: value})
                answers[q.id] = value
                suggest(catalog, dialogue, Answers(**answers))
                break
            except ValidationError:
                print("  choose from the list above")
            except ValueError as e:
                print(f"  {e}")
    result = suggest(catalog, dialogue, Answers(**answers))
    for kind in ("mediums", "styles"):
        print(f"\nSuggested {kind}:")
        for f in result[kind]:
            print(f"  {f['name']} (score {f['score']}): {'; '.join(f['why']) or 'no strong match'}")
            for w in f["watch_out"]:
                print(f"      watch out: {w}")
    print("\nRules for every choice: " + ", ".join(result["rules_for_every_choice"]))
    print(f"\n{result['next']}\n{result['basis']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brandos", description="Review and approve brand changes")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("validate", "check a brand's files and palette"), ("proposals", "list open proposals"),
                       ("approve", "review and approve a proposal"), ("reject", "reject a proposal")):
        p = sub.add_parser(name, help=text)
        p.add_argument("brand")
        if name in ("approve", "reject"):
            p.add_argument("proposal")
    sub.add_parser("art", help="answer the art questions and see suggested art forms")
    p = sub.add_parser("new", help="start a new brand in ./.brand-os/brands (or BRANDOS_BRANDS)")
    p.add_argument("brand")
    p.add_argument("name")
    args = parser.parse_args(argv)
    if args.command == "new":
        import os
        from .store import LOCAL
        store = Store(brands=None if os.environ.get("BRANDOS_BRANDS") else LOCAL.resolve())
        try:
            path = store.new(args.brand, args.name)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        print(f"Created {path}\nIt holds the sample's invented values. Replace every value and reason, "
              f"then run: brandos validate {args.brand}")
        return 0
    store = Store()
    if args.command == "art":
        return _art(store)

    try:
        if args.command == "validate":
            core, rules = store.core(args.brand), store.rules()
            findings = check_core(core)
            patterns = store.patterns(args.brand)
            shown = f", {len(patterns.patterns)} patterns" if patterns else ""
            print(f"{core.name} v{core.version}: files are valid, {len(rules)} rules loaded{shown}")
            _show(findings)
            return int(any(f.severity == "error" for f in findings))

        if args.command == "proposals":
            for p in store.proposals(args.brand):
                print(f"{p.id}  {p.path}: {p.old_value} -> {p.new_value}  ({p.reason})")
            return 0

        if not sys.stdin.isatty():
            print(f"'{args.command}' needs a person at a terminal.", file=sys.stderr)
            return 2

        if args.command == "reject":
            if input(f"Type {args.proposal} to reject it: ").strip() != args.proposal:
                print("Nothing changed.")
                return 1
            store.reject(args.brand, args.proposal)
            print("Rejected.")
            return 0

        p, changed, status, findings = store.preview(args.brand, args.proposal)
        print(f"{p.path} ({status}): {p.old_value} -> {p.new_value}\nReason:   {p.reason}")
        print(f"Evidence: {'; '.join(p.evidence) or 'none'}\nFrom:     {p.proposed_by}\nVersion:  {changed.version}\nChecks:")
        _show(findings)
        if input(f"Type {p.id} to approve it: ").strip() != p.id:
            print("Nothing changed.")
            return 1
        core = store.approve(args.brand, p.id, getpass.getuser())
        print(f"Approved. {core.name} is now v{core.version}.")
        return 0
    except (ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
