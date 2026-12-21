# SPEC: Phase 1 - the review test set

_Status: SHIPPED (2026-12-21). Drafted by the CEO 2026-12-20. Source: docs/PLAN.md Phase 1, items 13-15, and section 8b (rivals)._

### Problem
Brand OS reviews design work, but nothing shows how well. Today a review is checked only by unit tests of single
checks. There is no fixed set of realistic designs with a known right answer, so a change to rules, checks or the
review can make results worse and nobody notices. Phase 3 (the AI reviewer) needs the same set to be measured.

### Goal
A test set of sample designs for one sample company, each with the result a careful person expects, and a script
that runs the review on every sample and compares. Code checks must match exactly. Judgement cases must at least
reach the right person or AI rules, so nothing that needs judging is silently passed.

### Two kinds of expected result
1. **Code expectations** (exact, gated now): `passed_code_checks`, and for each listed rule id whether a code finding
   with that rule id and severity is present or absent.
2. **Judgement expectations** (recorded now, scored from Phase 3): the rule ids that must appear in `judge_now` or
   `for_people`, plus the verdict a careful person would give (`on_brand`, `off_brand`, `needs_changes`,
   `new_direction`) and one line why. Today the script only checks that those rule ids are routed to judgement; the
   verdict is stored for the Phase 3 reviewer to be scored against. Nothing produces a score: the report lists
   matches and mismatches per sample.

### Functional requirements
- FR-T1-01 `testset/` holds the set: `testset/README.md`, `testset/company.py` (builds the sample company), and one
  folder per sample, `testset/samples/<id>/` with `design.svg` (the design, for people and Phase 7), `values.yaml`
  (the values an agent would read back from the tool: pattern, colors, pairs, fonts, size) and `expected.yaml`.
- FR-T1-02 The sample company is built at run time into a temp folder by `testset/company.py`, only through
  `scaffold.init` and `Store` methods (propose_changes + approve for brand values, the person-only writers for
  rivals and logo, start_patterns for patterns). No brand file is written by hand (single-writer rule). The bundled
  `brands/sample` is never touched. Building twice gives byte-identical brand folders (pinned clock and ids).
- FR-T1-03 The sample company has: one brand with an approved palette, type and voice; two rivals with lead colours
  and at least one example each (an SVG); the three starter patterns plus one written pattern.
- FR-T1-04 At least these samples (PLAN item 13), each a real SVG that looks like what it claims:
  1. `on-brand-post-a` and 2. `on-brand-post-b` - two different on-brand posts (both pass; they differ on purpose).
  3. `unapproved-font` - otherwise on brand, a font not in the brand (code error).
  4. `approved-colour-misused` - only approved colours, but a pair that fails contrast (code error).
  5. `off-brand-agency-campaign` - off palette and off voice (code errors and judgement).
  6. `new-excellent-direction` - breaks no must, differs from the patterns (passes code; judged `new_direction`).
  7. `two-approved-differ-a` and 8. `two-approved-differ-b` - two approved designs that differ on purpose.
  9. `looks-like-a-rival` - uses the rival's lead colour and layout (code: rival distance; judgement).
  10. `weaker-than-a-rival` - on brand but no offer and no next step where the rival has both (judgement only).
- FR-T1-05 `expected.yaml` schema (pydantic model in `testset/expected.py`): `id`, `what` (one line), `code`
  (`passed`: bool, `present`: list of {rule, severity}, `absent`: list of rule ids), `judgement` (`route`: list of
  rule ids that must be routed to judging, `verdict`, `why`), `source` (who wrote the expectation and when).
- FR-T1-06 `scripts/run_testset.py` builds the company, runs `review.review` for every sample with its values, and
  compares. Output: a Markdown table (sample, code match yes/no, judgement routed yes/no, mismatches) and `--format
  json`. Exit 0 when every code expectation and every routing expectation holds, 1 otherwise, 2 on bad input.
- FR-T1-07 `tests/test_testset.py` runs the script in process and asserts exit 0 and one row per sample; plus a
  test that a planted wrong expectation makes it exit 1 with that sample named.
- FR-T1-08 A gate `testset` (`.venv/bin/python scripts/run_testset.py --quiet`) is added to `company/gates.config`
  at merge.

### Business rules
- BR-T1-01 Expectations are written by a person's standard before running the review, never copied from the
  review's output. The developer writes each `expected.yaml` from the sample's intent, then runs; a mismatch is
  investigated (sample wrong, expectation wrong, or Brand OS wrong) and reported, never silently "fixed".
- BR-T1-02 No score. The report counts matches per kind and lists mismatches.
- BR-T1-03 Rival examples are the sample company's own made-up rivals (fictional names, own SVGs). No real brand,
  logo or campaign is copied or named.
- BR-T1-04 The test set changes nothing under `brands/`.

### Acceptance
- `run_testset.py` on main: exit 0, 10 rows, every code and routing expectation met.
- Change `approved-colour-misused`'s expectation to `passed: true`: exit 1 naming that sample.
- Two builds of the company in different temp folders give equal brand folders (byte compare, paths aside).

### Scope
In: the set, the builder, the runner, the test, the gate. Out: reading values from SVG (Phase 7: `values.yaml` is
typed by hand from the SVG), AI judging (Phase 3), image search (Phase 4).

### Ownership
One developer. Owns `testset/**`, `scripts/run_testset.py`, `tests/test_testset.py`. Read-only: everything else.
A Brand OS defect found by the set is reported to the CEO, not fixed in this task.

### Open questions (with fallbacks)
- OQ-T1-01 Where a design's honest values make an expectation impossible today (e.g. "weaker than a rival" has no
  code check), the sample has empty `code.present` and relies on routing; fallback as written.
- OQ-T1-02 If a rule id needed for routing does not exist, report it; do not add rules.
