# ADR-020: An exception re-labels a warning as an ExceptedFinding, re-checked at every use; Finding is unchanged

Status: accepted (CEO, 2026-12-21)
Date: 2026-12-21

## Context

FR-P2-18: inside a project an excepted finding keeps its rule, message and value, shows owner, reason and expiry,
never disappears and never fails `passed_code_checks`. `Finding` is stored inside every proposal and decision
(`Proposal.findings`); widening its severity would let "excepted" leak into brand records. FR-P2-19 forbids
exceptions on must-pass rules and locked patterns. Expiry depends on today's date, which tests must control. The
audit of 7f70178 showed that checking only at `add_exception` is not enough: `exceptions.yaml` can be written by
hand, and a pattern can be locked after its exception was added.

## Decision

A new model `ExceptedFinding` (severity `excepted`, `was` always `warning`, the exception's id, owner, reason,
until) sits beside `Finding` in `CodeFinding`, used only in a project review. `policy.exception_problem(exception,
rules, patterns, pattern)` gives the reason an exception may not apply: an unknown or must_pass rule, or an
unknown or locked pattern (the one it names, or the reviewed one). It runs at add time
(`policy.check_exception`, with the owner, the adder's role and `until` within today..today+365) and again at
every use: `exceptions.apply_exceptions(findings, entries, pattern, today, rules, patterns)` never applies an
exception with a problem; the finding keeps its severity and the review's `exceptions_not_applied` says
"exception e<n> not applied: <why>". `checks.check_project` reports such an exception as an error. Every other
finding is returned, in order, with covered warnings re-labelled. `Store.today()` is the one clock.

## Consequences

- Brand proposals and decisions never carry an excepted finding; an error is never excepted.
- A hand-written or later-invalid exception is visible in the review and in `validate`, never silent.
- Cost: every consumer printing `code_findings` meets a third severity (the CLI's review screen, lane E).

## Scope

- `brandos/models.py` (`ExceptedFinding`, `CodeFinding`, `RuleException`, `ExceptionEnd`, `ExceptionLog`,
  `StoredReview.exceptions_not_applied`)
- `brandos/projects/policy.py`, `brandos/projects/exceptions.py`, `brandos/projects/checks.py`,
  `brandos/review.py`, `brandos/store.py` (`add_exception`, `end_exception`, `today`)

## Supersedes

none
