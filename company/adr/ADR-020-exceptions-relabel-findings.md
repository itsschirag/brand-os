# ADR-020: An exception re-labels a code finding as an ExceptedFinding; Finding is unchanged

Status: proposed
Date: 2026-12-21

## Context

FR-P2-18: inside a project an excepted finding keeps its rule, message and value, shows owner, reason and expiry,
never disappears and never fails `passed_code_checks`. `Finding` is stored inside every proposal and decision
(`Proposal.findings`); widening its severity would let "excepted" leak into brand records. FR-P2-19 forbids
exceptions on must-pass rules. Expiry depends on today's date, which tests must control.

## Decision

A new model `ExceptedFinding` (severity `excepted`, `was`, the exception's id, owner, reason, until) sits beside
`Finding` in `CodeFinding`, used only in a project review. `exceptions.apply_exceptions(findings, entries, pattern,
today)` returns every finding it got, in order, with covered ones re-labelled, and the ids of expired exceptions
that would have matched. `exceptions.check_exception` refuses a must_pass rule, an unknown or locked pattern, an
unknown owner and an `until` outside today..today+365. `Store.today()` is the one clock.

## Consequences

- Brand proposals and decisions never carry an excepted finding.
- Since every code error comes from a must_pass rule, an exception only ever re-labels warnings.
- Cost: every consumer printing `code_findings` meets a third severity (the CLI's review screen, lane E).

## Scope

- `brandos/models.py` (`ExceptedFinding`, `CodeFinding`, `RuleException`, `ExceptionEnd`, `ExceptionLog`)
- `brandos/projects/exceptions.py`, `brandos/review.py`, `brandos/store.py` (`add_exception`, `end_exception`, `today`)

## Supersedes

none
