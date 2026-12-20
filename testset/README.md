# Review test set

Ten sample designs (FR-T1-04) for one invented company, each with the result a careful person expects, and a script that runs
the Brand OS review on every sample and compares. A change to rules, checks or the review that makes results worse
shows up here. Phase 3 (the AI reviewer) is measured against the same set.

Run it from the repo root:

```
.venv/bin/python scripts/run_testset.py              # Markdown table
.venv/bin/python scripts/run_testset.py --format json
.venv/bin/python scripts/run_testset.py --quiet      # one line, plus any mismatches (the `testset` gate)
```

Exit 0 when every code and routing expectation holds, 1 when any does not, 2 when the set itself is broken (a missing
file, a schema error, a rule id that does not exist, values the review refuses). There is no score: the report counts
matches per kind and lists each mismatch.

## The sample company

`company.py` builds **Larkspur**, an invented refill shop for household cleaning products, into a temp folder on
every run. It uses only `scaffold.init` and `Store` methods: brand values are proposed as change sets and approved,
the rivals, their examples and the logo go through the person-only writers, and the patterns through
`start_patterns`. No brand file is written by hand, and the bundled `brands/` folder is only read (as the template
`brandos init` copies). The store's clock is pinned, so two builds give byte-identical brand folders.

- Palette: lead `#4A3B8F` (violet), glow `#F4B942`, ink `#1D1A2B`, paper `#FBF8F2`, alert `#B3261E`.
- Type: Young Serif (display), Work Sans (body).
- Patterns: the three starter patterns (`social-post`, `website-hero`, `business-card`) and `offer-post`, written by
  a person.
- Rivals: **Sudsworth** (lead `#1F6FEB`) and **Clarimop** (lead `#0F8B8D`). Both are made up, as is every rival
  example in `assets/rivals/`. Never add a real brand's name, logo or work here.

## A sample

`samples/<id>/` holds:

- `design.svg`: the design, a real drawing that looks like what the sample claims.
- `values.yaml`: what an agent would read back from the design tool: `pattern`, `colors`, `pairs`, `fonts`, `size`.
  Typed by hand from the SVG for now (Phase 7 reads them from the file); `tests/test_testset.py` checks the size,
  colours and fonts against the drawing.
- `expected.yaml`: the expected result (schema in `expected.py`):
  - `code`: `passed` (the review's `passed_code_checks`), `present` (each `{rule, severity}` that must appear in the
    code findings) and `absent` (rule ids with no code finding at all). Checked exactly.
  - `judgement`: `route` (rule ids that must reach a judge, in `judge_now` or `for_people`), `verdict` (`on_brand`,
    `off_brand`, `needs_changes` or `new_direction`) and `why`. Today only the routing is checked; the verdict is kept
    for the Phase 3 reviewer to be scored against.
  - `source`: who wrote the expectation and when.

## Writing an expectation

Write `expected.yaml` from the sample's intent, by a person's standard, **before** running the review. Never copy it
from the review's output. When a run disagrees, find out which is wrong: the sample, the expectation or Brand OS.
Report a Brand OS defect; do not change the expectation to hide it.

Where no code check can see what is wrong (a missing offer, a look-alike layout), leave `code.present` empty for it
and rely on `judgement.route` (OQ-T1-01). If a rule the expectation needs does not exist, report it; do not add rules
here (OQ-T1-02).

## Known gaps the set shows

- A design's colours are not compared with the rivals' lead colours. `open-color-space` checks only the brand's own
  lead, so `looks-like-a-rival` is caught as an unapproved value, not as a rival look-alike.
- A review routes every express and launch rule for the engine, so routing expectations catch only rules from other
  stages or engines. The rival rules `study-rivals-first` (discover and define stages) and `stand-apart` (brand and
  product engines) never reach a review of a post or a web page.
