# Review test set

Twenty sample designs for one invented company (the ten of FR-T1-04 and ten that pin check boundaries), each with
the result a careful person expects, and a script that runs the Brand OS review on every sample and compares. A change to rules, checks or the review that makes results worse
shows up here. Phase 3 (the AI reviewer) is measured against the same set.

Run it from the repo root:

```
.venv/bin/python scripts/run_testset.py              # Markdown table
.venv/bin/python scripts/run_testset.py --format json
.venv/bin/python scripts/run_testset.py --quiet      # one line, plus any mismatches (the `testset` gate)
```

Exit codes:

- 0: every code and routing expectation holds.
- 1: a mismatch. An expectation does not hold, or Brand OS refused a sample's values (a `BrandError` from the
  review, reported as "Brand OS refused the values").
- 2: bad input. The set itself is broken: a missing file, invalid YAML, a schema error or a rule id that does not exist.
- 3: an unexpected error. The last line of its traceback is printed.

The build and every review run with no `BRANDOS_*` variable set, so the machine's settings cannot change the result.
There is no score: the report counts matches per kind and lists each mismatch.

`tests/test_testset_mutants.py` plants known Brand OS bugs in a copy of `brandos/` (and drops the runner's inputs one
at a time) and checks that the set fails for each.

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
  Each `<text>` declares, on itself or a parent group, the colour it sits on (`data-bg`) and its use (`data-use`:
  `text` or `large_text`). A shape that is a ui part (a field edge, an icon) carries `data-use="ui"` and its own
  `data-bg`; its stroke, or its fill when it has none, is the foreground. Colours are `#rrggbb` or `none` only; `style`, `<style>`, gradients, `rgb()`, named colours,
  images and opacity under 1 are refused, so the test below can read every colour.
- `values.yaml`: what an agent would read back from the design tool: `pattern`, `colors`, `pairs`, `fonts`, `size`,
  and optionally `stage` and `engine`, which are passed to the review. `colors` lists every shape and background
  colour; a colour used only for text may be carried by its pair alone, as a design tool reports text colours with
  the text. Typed by hand from the SVG for now (Phase 7 reads them from the file); `tests/test_testset.py` checks the
  size, colours, pairs and fonts against the drawing.
- `expected.yaml`: the expected result (schema in `expected.py`):
  - `code`: `passed` (the review's `passed_code_checks`), `present` (each `{rule, severity}` that must appear in the
    code findings) and `absent` (rule ids with no code finding at all). Checked exactly.
  - `judgement`: checked on routing today; the verdict is kept for the Phase 3 reviewer to be scored against.
    - `route`: rule ids that must reach a judge, in `judge_now` or `for_people`.
    - `not_routed`: rule ids that must not, because they belong to another stage or engine.
    - `pattern_rules`: the pattern's AI rules, which must come back in `judge_now` marked `pattern_rule`.
    - `for_people_first`: rules a person must see first (must-pass human rules and the pattern's human rules), which
      must be in `for_people.first`.
    - `verdict` (`on_brand`, `off_brand`, `needs_changes` or `new_direction`) and `why`.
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
