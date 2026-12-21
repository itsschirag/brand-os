# WORRIES - maintained by the company. Open risks and unknowns, worst first.

1. **Approval policy is trust-based.** Any agent with shell can run `brandos approve` or edit `core.yaml`. Mitigated
   only by AGENTS.md and the frozen-surface registry (commit-time). Keep `brands/**` records frozen.
2. **Version drift (resolved in wave0, both 0.2.0):** still two files to bump by hand until Wave 1 single-sources it.
3. **Windows has no lock:** `store.py` skips `fcntl` on Windows (single-user only). Concurrent studio agents on
   Windows could race on brand writes.
4. **Lint/types unenforced** despite config; latent issues likely (see RESUME debt).
5. **No CI**, so the green ladder depends on someone running `company/run-gates.sh`.

6. **Migrations and hand-edit warnings:** a future schema migration rewrites core.yaml without a decision, so
   `edited_by_hand` would warn after it. No migration exists yet (schema 1 is first). Fix with a "migrated" decision
   outcome (models.py CR) when the first migration is written.
7. **`brandos` is not on PyPI.** The CI workflow `brandos init` writes runs `pip install brandos`, which fails until
   the package is published. Docs tell users to install from a copy. Publishing is an owner decision.
8. **Small CLI rough edges (Phase 0 follow-ups):** `validate` prints a bad brandos.toml error twice (settings and
   patterns); `migrate` does not check brandos.toml's schema_version; company.yaml with a newer schema_version gives
   "Input should be 1" under validate instead of "newer than this Brand OS reads"; company.yaml projects are not
   checked against real folders (docs do not claim they are).

9. (2026-12-20, found by the Phase 1 test set) A design's colours are never compared with rivals' colours.
   `open-color-space` checks only the brand's own lead (check_core); check_design has no rival check. A design in a
   rival's lead colour is caught only because that colour is not a brand colour, and the finding does not name the
   rival. Plan: add a design-level rival-colour check with the rival named (Phase 3 item 25a or Phase 7 item 32);
   then `looks-like-a-rival` in testset/ should expect it.
10. (2026-12-21, low) The brand book (brandos/builder/book.py) marks contrast with checks.MIN_CONTRAST, the fixed WCAG
    AA values, not the company's `thresholds.contrast` from brandos.toml. A company that raised its limits sees a book
    that passes pairs `review` fails. Fix: pass Config into the book. checks.MIN_CONTRAST is otherwise only a default.
11. CLOSED (2026-12-21): CR-15 fixed policy.exception_problem, and Store._merged_patterns refuses a pattern id held by both a sub-brand and its parent, so the case cannot arise from the chain. (was: lane B audit F8) `policy.exception_problem` keeps the last pattern for a repeated id. If a
    sub-brand's resolved pattern list can hold a child and a parent pattern with the same id, a locked child could be
    read as the parent's flexible one. Check how inherit.py resolves pattern ids before Phase 2 ships.
12. (2026-12-22, low) brandos/service.py keeps its own copy of review._sourced (lane E audit F7). CR-18 (PROPOSED) asks
    to make it public as review.sourced_patterns and allow the import in tests/test_p2_waist.py. The copies agree
    today; tests/test_p2_integration.py checks review vs store, not service. Decide CR-18 at the start of Phase 3.
13. (2026-12-22, low) validate: when both project.yaml and history.yaml of a project are unreadable, its submissions
    cannot be content-checked (check_submission needs a Project). Both file errors are reported and exit is 1.
