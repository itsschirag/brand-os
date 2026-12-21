"""The Phase 2 kernel catches its planted bugs (spec-phase2-projects.md, "Wave 1 integrated (integrator's gate)").

Each mutant m01-m33 is the architect's Wave 0 mutant (spec Part 2, "Wave 0 acceptance"), planted as one change to
a copy of the MERGED brandos/ in a temp folder: the plants of lanes A (store.py, workflow.py), B (exceptions.py) and
C (references.py, review.py), each re-checked against the merged source. The golden file and the lane test files
the mutant can reach run against the copy; at least one test must fail. The unchanged copy must pass the same files
first, or no mutant counts as caught. A mutant whose source line no longer exists fails its test, so a refactor of
the kernel updates this list on purpose.

Equivalent mutants left out: none. EQUIVALENT below is where one goes, with the reason.

Speed (about three minutes on a four-core laptop): every run is its own process, run side by side; a mutant stops at its first
failing test (`-x`); test_projects_store.py, the slow file (its fixtures build a company per test), runs only for a
mutant the other files did not catch, split in parts.
"""
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
STORE, WORKFLOW = "brandos/store.py", "brandos/projects/workflow.py"
EXCEPTIONS, REFERENCES, REVIEW = "brandos/projects/exceptions.py", "brandos/projects/references.py", "brandos/review.py"
DATA = ("rules", "art", "studio", "builder", "brands", "pyproject.toml")  # linked, read only
GOLDEN = "tests/test_golden_p2.py"
SLOW = "tests/test_projects_store.py"
# the test files that import each planted module, directly or through Store / review (golden reaches all)
REACH = {
    STORE: [GOLDEN, "tests/test_projects_review.py", SLOW],
    WORKFLOW: [GOLDEN, "tests/test_projects_workflow.py", SLOW],
    EXCEPTIONS: [GOLDEN, "tests/test_projects_exceptions.py", "tests/test_projects_checks.py", "tests/test_projects_review.py"],
    REFERENCES: [GOLDEN, "tests/test_projects_review.py", "tests/test_projects_brief.py"],
    REVIEW: [GOLDEN, "tests/test_projects_review.py"],
}
FILES = sorted({f for files in REACH.values() for f in files})
# Lane B's and lane C's own plant tests read the planted module's source and fail on the plant itself (its line is gone),
# not on behaviour, so they would credit every mutant of that file. They are never run here.
NOT_RUN = ("tests/test_projects_exceptions.py::test_each_planted_mutant_fails_its_test",
           "tests/test_projects_exceptions.py::test_the_unmutated_copy_passes_the_same_tests",
           "tests/test_projects_review.py::test_a_planted_mutant_fails_a_lane_c_check")
SLOW_PARTS = 4

MUTANTS = {
    # lane A: store.py and workflow.py
    "m01_withdraw_any_team": (WORKFLOW, '_one_of(person, WITHDRAW_BY, project, submission, "withdraw it")',
                              '_one_of(person, (*WITHDRAW_BY, "team"), project, submission, "withdraw it")'),
    "m02_stale_only_project_version": (WORKFLOW, "fields = [f for f in STALE_FIELDS if", 'fields = [f for f in ("project_version",) if'),
    "m03_reject_skips_stale": (STORE, "if changed and action in DECIDING_ACTIONS and not accept_stale:",
                               'if changed and action in ("approve", "request-changes") and not accept_stale:'),
    "m04_submit_no_basis_check": (STORE, "if changed := [k for k in now if reviewed.get(k) != now[k]]:", "if changed := []:"),
    "m05_submit_no_pattern_check": (STORE, "if review.pattern != pattern:", "if False:"),
    "m06_truncate_silently": (STORE, "data = _read_capped(fd, MAX_SUBMISSION_FILE_BYTES)", "data = _read_capped(fd, MAX_SUBMISSION_FILE_BYTES - 1)"),
    "m07_next_id_lexical": (WORKFLOW, "max(numbers, default=0)", 'int(max([str(n) for n in numbers], default="0"))'),
    "m08_no_lock_decide": (STORE, "            with _locked(folder):\n                seen = self._seen_revision",
                           "            with ExitStack():\n                seen = self._seen_revision"),
    "m09_paused_accepts": (WORKFLOW, 'if project.status != "active":', "if False:"),
    "m10_memory_basis_now": (STORE, "_memory_entry(project, record, latest, decision, source)",
                             '_memory_entry(project, record, latest.model_copy(update={"review": latest.review.model_copy('
                             'update={"basis": now})}), decision, source)'),
    "m11_append_redump": (STORE, 'text = old + ("" if not old or old.endswith("\\n") else "\\n") + piece',
                          'text = _dump({"schema_version": SCHEMA_VERSION, "entries": [e.model_dump(exclude_none=True) '
                          'for e in before] + [data]})'),
    "m12_own_work_only_r1": (WORKFLOW, "made = [r.id for r in revisions if r.submitted_by == person]", "made = []"),
    "m15_decide_on_r1": (STORE, "latest = revisions[-1]", "latest = revisions[0]"),
    "m16_ignore_project_lead_and_team": (WORKFLOW, '_one_of(person, SUBMIT_BY, project, None, "submit work")', "None"),
    "m17_no_revision_check": (STORE, "if seen != latest.id:", "if False:"),
    "m21_memory_dup_raises": (STORE, 'return _log_entries(_record_path(self._dir(brand), "memory", "index.yaml"), MemoryIndex)',
                              'es = _log_entries(_record_path(self._dir(brand), "memory", "index.yaml"), MemoryIndex)\n'
                              "        assert len({(e.project, e.submission) for e in es}) == len(es)\n        return es"),
    "m22_stage_follows_hardlink": (STORE, "if info.st_nlink != 1:", "if False:"),
    "m23_stage_in_record_tree": (STORE, "tmp = Path(root) / STAGING", "tmp = folder / STAGING"),
    "m24_anyone_changes_project": (STORE, 'policy.may_manage(company, changed_by, "change-project", current)', "None"),
    "m25_revise_no_review_check": (STORE, "        self._check_review(brand, project, record.pattern, review)\n", "        None\n"),
    "m26_own_work_latest_only": (WORKFLOW, "made = [r.id for r in revisions if r.submitted_by == person]",
                                 "made = [r.id for r in revisions[-1:] if r.submitted_by == person]"),
    "m30_withdraw_by_decider": (WORKFLOW, '        _one_of(person, WITHDRAW_BY, project, submission, "withdraw it")',
                                "        if who.role not in DECIDER_ROLES:\n"
                                '            _one_of(person, WITHDRAW_BY, project, submission, "withdraw it")'),
    "m31_add_exception_no_policy": (STORE, "policy.check_exception(exception,", "(lambda *a: None)(exception,"),
    "m32_repair_trusts_decisions": (STORE, "if policy.decision_problem(company, last, record, revisions, current) is not None:", "if False:"),
    "m33_no_decider_role": (STORE, '"decider_role": policy.person_of(company, decided_by).role, ', '"decider_role": None, '),
    # lane B: exceptions.py
    "m20_exception_ignores_lock": (EXCEPTIONS, "    problems = {e.id: why for e in active if (why := exception_problem(e, rules, patterns, pattern)) is not None}",
                                   "    problems = {}"),
    "m28_exc_last_dup": (EXCEPTIONS, "        if isinstance(entry, RuleException) and entry.id not in seen:", "        if isinstance(entry, RuleException):"),
    "m29_exc_reviewed_pattern_unchecked": (EXCEPTIONS, "exception_problem(e, rules, patterns, pattern)", "exception_problem(e, rules, patterns)"),
    # lane C: review.py and references.py
    "m13_refs_parent_memory": (REVIEW, "references.pick_references(store.memory(brand), brand,",
                               "references.pick_references(store.memory(brand) + [e for b in store.lineage(brand)[1:] "
                               "for e in store.memory(b.id)], brand,"),
    "m14_refs_no_project_first": (REFERENCES, "    approved = [e for e in approved if e.project == project] + [e for e in approved if e.project != project]\n", ""),
    "m18_refs_cross_project": (REFERENCES, '    if source == "project":', "    if False:"),
    "m19_refs_no_access": (REFERENCES, "    seen = set(visible_projects(company, person, brand, sorted({e.project for e in memory})))",
                           "    seen = {e.project for e in memory}"),
    "m27_memory_dup_not_withheld": (REFERENCES, "    doubled = dict.fromkeys((e.project, e.submission) for e in entries if counts[(e.project, e.submission)] > 1)",
                                    "    doubled = {}"),
}
EQUIVALENT: dict[str, str] = {}   # name -> why no test can tell it from the real code; such a mutant is skipped


@dataclass
class Run:
    code: int            # pytest's exit code; 1 means tests ran and at least one failed
    failed: list[str]    # node ids
    output: str


def _workspace(root: Path, mutant: str | None) -> Path:
    """A checkout in root: brandos/ and the tests copied (brandos/ to be changed), the data linked."""
    shutil.copytree(PROJECT / "brandos", root / "brandos", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(PROJECT / "tests", root / "tests", ignore=shutil.ignore_patterns("__pycache__"))
    for name in DATA:
        (root / name).symlink_to(PROJECT / name)
    if mutant is not None:
        file, old, new = MUTANTS[mutant]
        path = root / file
        text = path.read_text(encoding="utf-8")
        assert text.count(old) == 1, f"{file} no longer holds the line {mutant} changes: update the plant"
        path.write_text(text.replace(old, new), encoding="utf-8")
    return root


def _pytest(root: Path, tests: list[str], stop_at_first: bool, tag: str) -> Run:
    temp = root / f"tmp-{tag}"
    env = {k: v for k, v in os.environ.items() if not k.startswith("BRANDOS_")} | {
        "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"}
    args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", "-rf", f"--basetemp={temp}",
            *(["-x"] if stop_at_first else []), *[f"--deselect={n}" for n in NOT_RUN], *tests]
    try:
        out = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as e:
        return Run(-1, [], f"timed out: {e}")
    finally:
        shutil.rmtree(temp, ignore_errors=True)   # /tmp has a quota; a store run leaves many companies behind
    failed = re.findall(r"^FAILED (.+?)(?: - .*)?$", out.stdout, re.M)
    return Run(out.returncode, failed, out.stdout[-4000:] + out.stderr[-2000:])


def _parts(root: Path) -> list[list[str]]:
    """test_projects_store.py's node ids, dealt into SLOW_PARTS lists."""
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "--collect-only", "-p", "no:cacheprovider", SLOW],
                         cwd=root, env={**os.environ, "PYTHONPATH": str(root)}, capture_output=True, text=True, timeout=120)
    ids = [line for line in out.stdout.splitlines() if line.startswith(f"{SLOW}::")]
    assert ids, out.stdout + out.stderr
    return [ids[i::SLOW_PARTS] for i in range(SLOW_PARTS)]


def _combine(runs: list[Run]) -> Run:
    bad = [r for r in runs if r.code not in (0, 1)]
    code = bad[0].code if bad else max(r.code for r in runs)
    return Run(code, [n for r in runs for n in r.failed], "\n".join(r.output for r in (bad or runs) if r.code))


@pytest.fixture(scope="module")
def results(tmp_path_factory) -> dict[str, Run]:
    """The unchanged copy (every file, nothing stopped early) and every mutant, run side by side. A mutant's run of
    the slow file starts as soon as its other files are done and did not catch it."""
    live = [n for n in MUTANTS if n not in EQUIVALENT]
    roots = {"unchanged": _workspace(tmp_path_factory.mktemp("unchanged"), None)}
    roots |= {n: _workspace(tmp_path_factory.mktemp(n), n) for n in live}
    parts = _parts(roots["unchanged"])
    runs: dict[str, list[Run]] = {name: [] for name in roots}
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        def start(name: str, tests: list[str], tag: str) -> None:
            waiting[pool.submit(_pytest, roots[name], tests, name != "unchanged", tag)] = (name, tag)

        waiting: dict[Future, tuple[str, str]] = {}
        for i, part in enumerate(parts):   # the longest runs first
            start("unchanged", part, f"slow{i}")
        start("unchanged", [f for f in FILES if f != SLOW], "fast")
        for name in live:
            start(name, [f for f in REACH[MUTANTS[name][0]] if f != SLOW], "fast")
        while waiting:
            done, _ = wait(waiting, return_when=FIRST_COMPLETED)
            for future in done:
                name, tag = waiting.pop(future)
                runs[name].append(run := future.result())
                if name != "unchanged" and tag == "fast" and run.code == 0 and SLOW in REACH[MUTANTS[name][0]]:
                    for i, part in enumerate(parts):
                        start(name, part, f"slow{i}")
    return {name: _combine(found) for name, found in runs.items()}


def test_the_unchanged_copy_passes(results):
    """Without this, a copy that fails for another reason would make every mutant look caught."""
    found = results["unchanged"]
    assert found.code == 0 and not found.failed, found.output


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_mutant_fails_a_test(results, name):
    if name in EQUIVALENT:
        pytest.skip(f"equivalent: {EQUIVALENT[name]}")
    assert results["unchanged"].code == 0, "the unchanged copy fails, so no mutant counts as caught"
    found = results[name]
    assert found.code == 1 and found.failed, f"{name} survived (exit {found.code}):\n{found.output}"
    print(f"{name}: caught by {found.failed[0]}")
