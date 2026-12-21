"""The test set catches planted Brand OS bugs (Phase 1 audit, finding 8; FR-T1-06, FR-T1-07).

Each mutant changes one line of a copy of brandos/ (or of the runner's inputs) in a temp folder; the set is run against
the copy and must not exit 0. The mutants are the auditor's, from the Phase 1 audit of the test set. A mutant whose
source line no longer exists fails the test, so a refactor of checks.py or review.py updates this list on purpose.

Left out, with the reason:
- drop-retired (`if value in retired:` -> `if False:`): equivalent at the set's granularity. A retired colour still
  falls through to the "not in the brand" branch, which gives the same use-approved-values error; only the message
  differs, and expectations compare rule and severity, never message text.
"""
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
CHECKS, REVIEW, MODELS, RUNNER = "brandos/checks.py", "brandos/review.py", "brandos/models.py", "scripts/run_testset.py"
LINKED = ("rules", "art", "studio", "builder", "brands", "testset", "pyproject.toml")  # read only; never changed

MUTANTS = {
    "drop-font-check": (CHECKS, "        if font.casefold() not in allowed:", "        if False:"),
    "drop-contrast-check": (CHECKS, '        out += _contrast(p.foreground, p.background, p.use, f"{p.foreground} on {p.background}", '
                            "config.thresholds.contrast)", "        pass"),
    "text-contrast-3.0": (CHECKS, "    ratio, need = contrast(fg, bg), getattr(limits, use)",
                          "    ratio, need = contrast(fg, bg), min(getattr(limits, use), 3.0)"),
    "large-text-uses-text-limit": (CHECKS, "    ratio, need = contrast(fg, bg), getattr(limits, use)",
                                   "    ratio, need = contrast(fg, bg), max(getattr(limits, use), 4.5)"),
    "drop-colour-check": (CHECKS, "        if value in approved:\n            continue", "        continue"),
    "no-human-routing": (REVIEW, '    human = [r for r in rules if r.judge == "human"]', "    human = []"),
    "no-ai-routing": (REVIEW, '                 for r in rules if r.judge == "ai"]', "                 for r in rules if False]"),
    "route-everything": (REVIEW, "    rules = [r for r in store.rules(stage, engine)\n             if r.id in named or stage or REVIEW_STAGES & set(r.stages)]",
                         "    rules = list(store.rules())"),
    "ignore-pattern-rules": (REVIEW, "    named = set(chosen.rules) if chosen else set()", "    named = set()"),
    "ignore-engine": (REVIEW, "    engine = engine or (chosen.engine if chosen else None)", "    engine = None"),
    "drop-pattern-colour-branch": (CHECKS, "        if (names := keys.get(value)) and not set(names) & set(pattern.colors):", "        if False:"),
    "drop-size-check": (CHECKS, '    if size and pattern.sizes and size.replace(" ", "").lower() not in pattern.sizes:', "    if False:"),
    "fonts-case-sensitive": (CHECKS, "        if font.casefold() not in allowed:", "        if font not in {i.value for i in core.type.values()}:"),
    "drop-check-pattern": (REVIEW, "        findings += check_pattern(core, chosen, colors, pairs, fonts, size, config)", "        pass"),
    "first-font-skipped": (CHECKS, "    for font in dict.fromkeys(font_family(f) for f in fonts):\n        if font.casefold() not in allowed:",
                           "    for font in dict.fromkeys(font_family(f) for f in fonts[1:]):\n        if font.casefold() not in allowed:"),
    "pair-colours-not-checked": (CHECKS, "    used = dict.fromkeys([normalize(c) for c in colors] + [v for p in pairs for v in (p.foreground, p.background)])\n"
                                 "    for value in used:\n        if value in approved:",
                                 "    used = dict.fromkeys([normalize(c) for c in colors])\n    for value in used:\n        if value in approved:"),
    "passed-ignores-contrast-errors": (REVIEW, '"passed_code_checks": not any(f.severity == "error" for f in findings),',
                                       '"passed_code_checks": not any(f.severity == "error" and f.rule != "readable-contrast" for f in findings),'),
    # the contrast limits themselves: ContrastLimits' defaults are the limits the review applies (CEO plants)
    "text-limit-4.0": (MODELS, "    text: float = Field(default=4.5, ge=1, le=21)", "    text: float = Field(default=4.0, ge=1, le=21)"),
    "large-text-limit-2.0": (MODELS, "    large_text: float = Field(default=3.0, ge=1, le=21)",
                             "    large_text: float = Field(default=2.0, ge=1, le=21)"),
    "ui-limit-1.0": (MODELS, "    ui: float = Field(default=3.0, ge=1, le=21)", "    ui: float = Field(default=1.0, ge=1, le=21)"),
    "ui-limit-4.0": (MODELS, "    ui: float = Field(default=3.0, ge=1, le=21)", "    ui: float = Field(default=4.0, ge=1, le=21)"),  # the passing side
    # the runner's own inputs: a value the runner stops passing must not go unnoticed
    "runner-drops-colors": (RUNNER, "colors=values.colors,", "colors=[],"),
    "runner-drops-pairs": (RUNNER, "pairs=values.pairs,", "pairs=[],"),
    "runner-drops-fonts": (RUNNER, "fonts=values.fonts,", "fonts=[],"),
    "runner-drops-engine": (RUNNER, "engine=values.engine,", "engine=None,"),
    "runner-drops-stage": (RUNNER, "stage=values.stage)", "stage=None)"),
}


def _workspace(root: Path) -> Path:
    """A checkout in root: brandos/ and the runner copied (to be changed), the data linked."""
    shutil.copytree(PROJECT / "brandos", root / "brandos", ignore=shutil.ignore_patterns("__pycache__"))
    (root / "scripts").mkdir()
    shutil.copy2(PROJECT / RUNNER, root / RUNNER)
    for name in LINKED:
        (root / name).symlink_to(PROJECT / name)
    return root


def _mutate(root: Path, file: str, old: str, new: str) -> None:
    path = root / file
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{file} no longer holds the line this mutant changes"
    path.write_text(text.replace(old, new), encoding="utf-8")


def _run(root: Path) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("BRANDOS_")} | {"PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, RUNNER, "--quiet"], cwd=root, env=env, capture_output=True, text=True, timeout=120)


@pytest.fixture(scope="module")
def results(tmp_path_factory) -> dict[str, subprocess.CompletedProcess]:
    """The unchanged copy and every mutant, run side by side."""
    roots = {"unchanged": _workspace(tmp_path_factory.mktemp("unchanged"))}
    for name, (file, old, new) in MUTANTS.items():
        roots[name] = _workspace(tmp_path_factory.mktemp(name))
        _mutate(roots[name], file, old, new)
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(roots, pool.map(_run, roots.values()), strict=True))


def test_the_unchanged_copy_passes(results):
    """Without this, a copy that fails for another reason would make every mutant look caught."""
    assert results["unchanged"].returncode == 0, results["unchanged"].stdout + results["unchanged"].stderr


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_mutant_fails_the_set(results, name):
    found = results[name]
    assert found.returncode == 1, f"{name} left the set at exit {found.returncode}:\n{found.stdout}{found.stderr}"
