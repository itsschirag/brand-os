#!/usr/bin/env python3
"""Run the review on every test set sample and compare it with the expected result (FR-T1-06).

Builds the sample company in a temp folder, runs brandos.review.review on each sample's values.yaml and compares the
result with its expected.yaml. Code expectations must match exactly; judgement expectations must at least be routed
to judging (judge_now or for_people). The verdicts are only recorded: Phase 3 scores them. No score is given; the
report counts matches per kind and lists every mismatch (BR-T1-02).

Run: .venv/bin/python scripts/run_testset.py [--format md|json] [--quiet] [--samples DIR]
The `testset` gate runs it with --quiet (FR-T1-08).
Exit 0 when every code and routing expectation holds, 1 when any does not, 2 on bad input.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # this checkout's brandos and testset, not an installed copy
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from brandos.errors import BrandError  # noqa: E402
from brandos.review import review  # noqa: E402
from brandos.store import Store, errors_text  # noqa: E402
from testset import company  # noqa: E402
from testset.expected import Expected, Values  # noqa: E402

SAMPLES = ROOT / "testset" / "samples"
SAMPLE_FILES = ("design.svg", "values.yaml", "expected.yaml")


class BadInput(Exception):
    """The test set itself is broken: a missing file, invalid YAML, a schema error or an unknown rule id."""


def _yaml(path: Path, model):
    try:
        return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except yaml.YAMLError as e:
        raise BadInput(f"{path} is not valid YAML: {e}") from None
    except ValidationError as e:
        raise BadInput(f"{path}: {errors_text(e)}") from None


def load_samples(folder: Path) -> list[tuple[Values, Expected]]:
    """Every sample folder's values and expectation, sorted by id."""
    if not folder.is_dir():
        raise BadInput(f"{folder} is not a folder")
    found = []
    for sample in sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        if missing := [f for f in SAMPLE_FILES if not (sample / f).is_file()]:
            raise BadInput(f"sample {sample.name} has no {', '.join(missing)}")
        expected = _yaml(sample / "expected.yaml", Expected)
        if expected.id != sample.name:
            raise BadInput(f"{sample / 'expected.yaml'} has id '{expected.id}' but is in folder '{sample.name}'")
        found.append((_yaml(sample / "values.yaml", Values), expected))
    if not found:
        raise BadInput(f"{folder} holds no samples")
    return found


def _check_rule_ids(store: Store, samples: list[tuple[Values, Expected]]) -> None:
    """OQ-T1-02: an expectation may only name rules that exist; a missing one is reported, never added here."""
    known = {r.id for r in store.rules()}
    for _, expected in samples:
        if unknown := sorted(expected.rule_ids() - known):
            raise BadInput(f"sample {expected.id} names rules that do not exist: {', '.join(unknown)}")


def code_mismatches(result: dict[str, Any], expected: Expected) -> list[str]:
    """Every way the review's code results differ from the code expectation."""
    out = []
    want = expected.code
    if result["passed_code_checks"] != want.passed:
        out.append(f"passed_code_checks is {str(result['passed_code_checks']).lower()}, expected {str(want.passed).lower()}")
    findings = result["code_findings"]
    for f in want.present:
        if not any(x["rule"] == f.rule and x["severity"] == f.severity for x in findings):
            out.append(f"no {f.severity} finding for {f.rule}")
    for rule in want.absent:
        out += [f"unexpected {x['severity']} finding for {rule}: {x['message']}" for x in findings if x["rule"] == rule]
    return out


def routed(result: dict[str, Any]) -> set[str]:
    """The rule ids the review leaves to a judge: AI rules to judge now, and rules for people."""
    people = result["for_people"]
    return {r["id"] for r in result["judge_now"]} | {r["id"] for r in people["first"]} | set(people["also"])


def routing_mismatches(result: dict[str, Any], expected: Expected) -> list[str]:
    sent = routed(result)
    return [f"{rule} is not routed to judging" for rule in expected.judgement.route if rule not in sent]


def run(folder: Path = SAMPLES) -> dict[str, Any]:
    """Build the company, review every sample and compare. Raises BadInput when the set cannot be run."""
    samples = load_samples(folder)
    with tempfile.TemporaryDirectory(prefix="brandos-testset-") as tmp:
        target = Path(tmp) / "larkspur-brand"
        target.mkdir()
        try:
            store = company.build(target)
        except BrandError as e:
            raise BadInput(f"cannot build the sample company: {e}") from None
        _check_rule_ids(store, samples)
        rows = []
        for values, expected in samples:
            try:
                result = review(store, company.BRAND, pattern=values.pattern, colors=values.colors, pairs=values.pairs,
                                fonts=values.fonts, size=values.size)
            except (BrandError, ValueError) as e:
                raise BadInput(f"sample {expected.id}: the review refused its values: {e}") from None
            code, routing = code_mismatches(result, expected), routing_mismatches(result, expected)
            rows.append({"id": expected.id, "code_match": not code, "routed": not routing,
                         "mismatches": {"code": code, "routing": routing},
                         "expected_verdict": expected.judgement.verdict, "why": expected.judgement.why})
    counts = {"samples": len(rows), "code_match": sum(r["code_match"] for r in rows), "routed": sum(r["routed"] for r in rows)}
    return {"brand": company.BRAND, "samples": rows, "counts": counts}


def ok(report: dict[str, Any]) -> bool:
    return all(r["code_match"] and r["routed"] for r in report["samples"])


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def summary(report: dict[str, Any]) -> str:
    c = report["counts"]
    return f"Code expectations met: {c['code_match']} of {c['samples']} samples. Routing met: {c['routed']} of {c['samples']} samples."


def markdown(report: dict[str, Any]) -> str:
    lines = ["| sample | code match | judgement routed | mismatches |", "|---|---|---|---|"]
    for r in report["samples"]:
        found = r["mismatches"]["code"] + r["mismatches"]["routing"]
        lines.append(f"| {r['id']} | {'yes' if r['code_match'] else 'no'} | {'yes' if r['routed'] else 'no'} | "
                     f"{_cell('; '.join(found)) or 'none'} |")
    return "\n".join([*lines, "", summary(report)])


def failures(report: dict[str, Any]) -> str:
    return "\n".join(f"{r['id']}: {m}" for r in report["samples"] for m in r["mismatches"]["code"] + r["mismatches"]["routing"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the review on every test set sample and compare.")
    parser.add_argument("--format", choices=("md", "json"), default="md")
    parser.add_argument("--quiet", action="store_true", help="print one summary line, and the mismatches if any")
    parser.add_argument("--samples", type=Path, default=SAMPLES, help="the folder of sample folders")
    args = parser.parse_args(argv)
    try:
        report = run(args.samples)
    except BadInput as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    passed = ok(report)
    if args.format == "json":
        print(json.dumps(report, indent=2))
    elif args.quiet:
        print(summary(report) + ("" if passed else "\n" + failures(report)))
    else:
        print(markdown(report))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
