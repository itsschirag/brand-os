"""The shapes of a sample's values.yaml and expected.yaml (FR-T1-01, FR-T1-05).

values.yaml holds what an agent would read back from the design tool. expected.yaml holds the result a careful
person expects, written from the sample's intent before the review was run (BR-T1-01).
"""
from typing import Literal

from pydantic import Field, model_validator

from brandos.models import Day, DesignPair, Line, Slug, Strict

Verdict = Literal["on_brand", "off_brand", "needs_changes", "new_direction"]


class Values(Strict):
    """The values read back from one design: the review's inputs, typed by hand from design.svg (Phase 7 reads them)."""
    pattern: Slug | None = None
    colors: list[str] = []
    pairs: list[DesignPair] = []
    fonts: list[str] = []
    size: str | None = None


class CodeFinding(Strict):
    rule: Slug
    severity: Literal["error", "warning"]


class CodeExpectation(Strict):
    """Exact, gated now: passed_code_checks, findings that must be there, and rule ids with no finding at all."""
    passed: bool
    present: list[CodeFinding] = []
    absent: list[Slug] = []

    @model_validator(mode="after")
    def _consistent(self):
        if both := {f.rule for f in self.present} & set(self.absent):
            raise ValueError(f"a rule is both present and absent: {', '.join(sorted(both))}")
        if self.passed and any(f.severity == "error" for f in self.present):
            raise ValueError("passed is true but an error finding is expected")
        return self


class JudgementExpectation(Strict):
    """Recorded now, scored from Phase 3: the rules that must reach a judge, and the verdict a careful person gives."""
    route: list[Slug] = []
    verdict: Verdict
    why: Line


class Source(Strict):
    by: Line
    date: Day
    note: Line | None = None


class Expected(Strict):
    id: Slug
    what: Line
    code: CodeExpectation
    judgement: JudgementExpectation
    source: Source = Field(description="who wrote the expectation and when")

    def rule_ids(self) -> set[str]:
        return {f.rule for f in self.code.present} | set(self.code.absent) | set(self.judgement.route)
