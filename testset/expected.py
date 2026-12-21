"""The shapes of a sample's values.yaml and expected.yaml (FR-T1-01, FR-T1-05).

values.yaml holds what an agent would read back from the design tool. expected.yaml holds the result a careful
person expects, written from the sample's intent before the review was run (BR-T1-01).
"""
from typing import Literal

from pydantic import Field, model_validator

from brandos.models import Day, DesignPair, Engine, Hex, Line, Slug, Strict

Verdict = Literal["on_brand", "off_brand", "needs_changes", "new_direction"]
Stage = Literal["discover", "define", "express", "launch", "grow", "mature"]


class Values(Strict):
    """The values read back from one design: the review's inputs, typed by hand from design.svg (Phase 7 reads them).

    colors holds the colours of shapes and backgrounds; a colour that appears only as text may be carried by pairs
    alone, as a design tool reports text colours with the text. stage and engine are passed to the review when set.
    """
    pattern: Slug | None = None
    stage: Stage | None = None
    engine: Engine | None = None
    colors: list[Hex] = []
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
        return self


class JudgementExpectation(Strict):
    """Recorded now, scored from Phase 3: the rules that must reach a judge, and the verdict a careful person gives.

    route: rule ids that must reach a judge (judge_now or for_people). not_routed: rule ids that must not, because
    they belong to another stage or engine. pattern_rules: the pattern's AI rules, which must come back in judge_now
    marked pattern_rule. for_people_first: rules a person must see first (must_pass human rules and the pattern's
    human rules), which must be in for_people.first.
    """
    route: list[Slug] = []
    not_routed: list[Slug] = []
    pattern_rules: list[Slug] = []
    for_people_first: list[Slug] = []
    verdict: Verdict
    why: Line

    @model_validator(mode="after")
    def _not_routed_is_apart(self):
        if both := set(self.not_routed) & {*self.route, *self.pattern_rules, *self.for_people_first}:
            raise ValueError(f"a rule is both routed and not routed: {', '.join(sorted(both))}")
        return self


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
        j = self.judgement
        return ({f.rule for f in self.code.present} | set(self.code.absent) | set(j.route) | set(j.not_routed)
                | set(j.pattern_rules) | set(j.for_people_first))
