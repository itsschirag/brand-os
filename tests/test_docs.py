"""Docs (lane E, FR-P0-15): every `brandos <command>` shown in README.md, CHANGELOG.md and docs/*.md (except
docs/PLAN.md, the owner's plan, which names commands that do not exist yet) is a real subcommand with real flags.

The commands and flags come from the CLI's own argparse parser, captured from brandos.cli.main, never from a list
kept here: a renamed flag or a removed command fails this test until the docs follow.
"""
import argparse
import re
import shlex
from pathlib import Path

import pytest

from brandos import cli

PROJECT = Path(__file__).resolve().parent.parent
PAGES = ("docs/use-the-whole-thing.md", "docs/add-to-your-stack.md", "docs/upgrade.md")
DOCS = sorted({PROJECT / "README.md", PROJECT / "CHANGELOG.md",
               *(p for p in (PROJECT / "docs").glob("*.md") if p.name != "PLAN.md")})

FENCE = re.compile(r"^```.*?^```", re.S | re.M)
NOT_SHELL = ("```python", "```mermaid", "```json", "```toml")
COMMENT = re.compile(r"(?:^|\s)#(?:\s.*)?$")  # a shell or YAML comment; '#1F5C4A' is not one
SPAN = re.compile(r"`([^`\n]+)`")
# `brandos` as a command word: not part of brandos-mcp, brandos.toml, .brandos or brandos[mcp], and not the package
# name after `pip install`.
CALL = re.compile(r"(?<![\w.-])brandos(?=\s+\S)")
SHELL_END = re.compile(r"\s(?:\|\|?|&&|;|2?>|#)\s|\s#\S*$|\s\|\s")
FLAG = re.compile(r"--[a-z][a-z0-9-]*")
PLACEHOLDER = re.compile(r"[<>\[\]]|\.\.\.|\\\|")


class _Captured(Exception):
    def __init__(self, parser):
        self.parser = parser


@pytest.fixture(scope="module")
def parser() -> argparse.ArgumentParser:
    """The real top-level parser main() builds, caught as main() asks it to parse."""
    def capture(self, args=None, namespace=None):
        raise _Captured(self)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(argparse.ArgumentParser, "parse_args", capture)
        try:
            cli.main([])
        except _Captured as caught:
            return caught.parser
    raise AssertionError("brandos.cli.main never parsed its arguments")


def _subcommands(p: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    found: dict[str, argparse.ArgumentParser] = {}
    for action in p._actions:
        if isinstance(action, argparse._SubParsersAction):
            found.update(action.choices)
    return found


def _flags(p: argparse.ArgumentParser) -> set[str]:
    return {s for action in p._actions for s in action.option_strings}


def _code_texts(text: str) -> list[tuple[str, bool]]:
    """Where a doc shows a command: lines of fenced code blocks, without comments (meant to be run as written), and
    inline code spans (often a command named in a sentence, such as `brandos init`). Blocks in a language that is not
    a shell (Python, a diagram) are skipped: `from brandos import ...` is not a command."""
    blocks = [(COMMENT.sub("", line), True) for block in FENCE.findall(text) if not block.startswith(NOT_SHELL)
              for line in block.splitlines()[1:-1]]
    return blocks + [(span, False) for span in SPAN.findall(FENCE.sub("", text))]


def calls_in(text: str) -> list[tuple[str, bool]]:
    """Every `brandos ...` call shown in a Markdown text, from `brandos` to the end of the shell command, and whether
    it sits in a code block (so it must parse as written)."""
    found = []
    for code, runnable in _code_texts(text):
        for m in CALL.finditer(code):
            if re.search(r"\binstall\s+$", code[:m.start()]):
                continue  # pip install brandos: the package, not the command
            rest = code[m.start():]
            end = SHELL_END.search(rest)
            found.append(((rest[:end.start()] if end else rest).strip(), runnable))
    return found


def commands_in(text: str) -> list[str]:
    return [command for command, _ in calls_in(text)]


def problems(parser: argparse.ArgumentParser, command: str, runnable: bool = True) -> list[str]:
    """What is wrong with one documented command: an unknown subcommand, an unknown flag, or (for a runnable command
    with no placeholders) arguments the real parser refuses. Empty when it is real."""
    try:
        words = shlex.split(command)[1:]
    except ValueError:
        words = command.split()[1:]
    current, path = parser, ["brandos"]
    while (subs := _subcommands(current)) and words and not words[0].startswith("-"):
        word = words.pop(0)
        if word not in subs:
            return [f"'{' '.join(path)} {word}' is not a command (choose from {', '.join(sorted(subs))})"]
        current, path = subs[word], [*path, word]
    if subs and not words:
        return [f"'{' '.join(path)}' needs a subcommand"]
    bad = [f"'{' '.join(path)}' has no flag {flag}" for w in words for flag in FLAG.findall(w)
           if w.lstrip("[").startswith("--") and flag not in _flags(current)]
    if bad or not runnable or PLACEHOLDER.search(command):
        return bad
    try:
        parser.parse_args(shlex.split(command)[1:])
    except SystemExit as e:
        if e.code:  # --help exits 0
            return [f"the brandos parser refuses '{command}'"]
    return []


def documented() -> list[tuple[str, str, bool]]:
    return [(p.relative_to(PROJECT).as_posix(), c, run) for p in DOCS for c, run in calls_in(p.read_text(encoding="utf-8"))]


def test_docs_pages_and_changelog_exist():
    """FR-P0-15: the three Phase 0 pages and the changelog exist, and each page shows brandos commands."""
    for page in PAGES:
        assert commands_in((PROJECT / page).read_text(encoding="utf-8")), f"{page} shows no brandos command"
    changelog = (PROJECT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(r"^## \[0\.3\.0\]", changelog, re.M) and re.search(r"^## \[0\.2\.0\]", changelog, re.M)


def test_every_documented_command_is_real(parser):
    """FR-P0-15: every brandos command in README.md, CHANGELOG.md and docs/*.md is a real subcommand with real
    flags, and a command written out in full parses."""
    found = documented()
    assert len(found) > 20, "the extractor found almost no commands; it is probably broken"
    wrong = [f"{where}: {command}: {p}" for where, command, run in found for p in problems(parser, command, run)]
    assert not wrong, "\n".join(wrong)


def test_every_command_is_documented(parser):
    """FR-P0-15: each top-level command the CLI has appears somewhere in the docs, so a new command is not left out."""
    shown = {c.split()[1] for _, c, _ in documented()}
    assert not set(_subcommands(parser)) - shown


@pytest.mark.parametrize("command, why", [
    ("brandos frobnicate acme", "not a command"),
    ("brandos brand add acme", "not a command"),
    ("brandos review acme --colour '#1F5C4A'", "no flag --colour"),
    ("brandos init acme [--title NAME]", "no flag --title"),
    ("brandos review acme --format xml", "refuses"),
    ("brandos approve acme", "refuses"),
    ("brandos studio", "needs a subcommand"),
])
def test_checker_rejects_what_is_not_real(parser, command, why):
    """The checker is not vacuous: each of these must be named as wrong."""
    assert any(why in p for p in problems(parser, command)), problems(parser, command)


def test_extractor_finds_commands_and_skips_other_names():
    text = ("Run `brandos validate`, not `brandos.toml` or `brandos-mcp`; `pip install brandos` installs it.\n"
            "```bash\n.venv/bin/brandos review acme --format json > review.json  # save it\n"
            "- run: pip install brandos   # pin it\n```\n```python\nfrom brandos import service\n```\n")
    assert commands_in(text) == ["brandos review acme --format json", "brandos validate"]
