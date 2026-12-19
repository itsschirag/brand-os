"""Docs (lane E, FR-P0-15): every `brandos <command>` shown in README.md, CHANGELOG.md and docs/*.md (except
docs/PLAN.md, the owner's plan, which names commands that do not exist yet) is a real subcommand with real flags and
arguments the CLI accepts.

The commands, flags and choices come from the CLI's own argparse parser, captured from brandos.cli.main, never from a
list kept here: a renamed flag, a removed choice or a removed command fails this test until the docs follow.

Where a command is shown: fenced code blocks (``` or ~~~, also indented in a list item, with `\\` continuations
joined), inline code spans and <code> tags. Fences in a language that is not a shell (Python, JSON, TOML, a diagram)
are skipped. Placeholders (`<id>`, `NAME`, the flag's metavar) are replaced with a valid dummy value, and
`a | b | c` in prose is checked once per alternative, so every documented command is parsed in full. A span that is
only a command's name, such as `brandos review`, names the command and is not parsed for arguments.
"""
import argparse
import html
import itertools
import re
import shlex
from pathlib import Path

import pytest

from brandos import cli

PROJECT = Path(__file__).resolve().parent.parent
PAGES = ("docs/use-the-whole-thing.md", "docs/add-to-your-stack.md", "docs/upgrade.md")
DOCS = sorted({PROJECT / "README.md", PROJECT / "CHANGELOG.md",
               *(p for p in (PROJECT / "docs").glob("*.md") if p.name != "PLAN.md")})

FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([\w+-]*)")
NOT_SHELL = {"python", "py", "mermaid", "json", "toml"}
SPAN = re.compile(r"(`+)(.+?)\1|<code>(.*?)</code>")
COMMENT = re.compile(r"(?:^|\s)#(?:\s.*)?$")  # a shell or YAML comment; '#1F5C4A' is not one
# `brandos` as a command word: not part of brandos-mcp, brandos.toml, .brandos or brandos[mcp].
CALL = re.compile(r"(?<![\w.-])brandos(?=\s+\S)")
PACKAGE = re.compile(r"\b(?:install|from|import)\s+$")  # pip install brandos, from brandos import ...: not the command
BLOCK_END = re.compile(r"\s(?:\|\|?|&&|;|2?>)(?:\s|$)")  # a shell pipe, list or redirection ends the command
SPAN_END = re.compile(r"\s(?:\|\||&&|;|2?>)(?:\s|$)")    # in prose, ` | ` separates alternatives instead
SHORT_FLAG = re.compile(r"^-[A-Za-z]$")
FLAG = re.compile(r"^--?[A-Za-z][\w-]*")
DUMMY = "x"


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


def _options(p: argparse.ArgumentParser) -> dict[str, argparse.Action]:
    return {s: action for action in p._actions for s in action.option_strings}


# --- finding the commands ----------------------------------------------------------------------------------------

def _blocks_and_prose(text: str) -> tuple[list[str], str]:
    """Shell lines of fenced blocks (continuations joined, comments dropped) and the text outside every fence."""
    lines, prose, fence, skip, pending = [], [], None, False, ""
    for line in text.splitlines():
        m = FENCE.match(line)
        if fence is None and m:
            fence, skip = m.group(2), m.group(3).lower() in NOT_SHELL
            continue
        if fence is not None:
            if line.strip().startswith(fence[0] * 3) and not line.strip().strip(fence[0]):
                fence = None
                if pending:
                    lines.append(pending)
                pending = ""
            elif not skip:
                code = COMMENT.sub("", line.strip())
                if code.endswith("\\"):
                    pending += code[:-1] + " "
                else:
                    lines.append(pending + code)
                    pending = ""
            continue
        prose.append(line)
    return lines, "\n".join(prose)


def _spans(prose: str) -> list[str]:
    return [html.unescape(m.group(3)) if m.group(3) is not None else m.group(2).strip() for m in SPAN.finditer(prose)]


def _cut(code: str, end: re.Pattern) -> list[str]:
    found = []
    for m in CALL.finditer(code):
        if PACKAGE.search(code[:m.start()]):
            continue
        rest = code[m.start():]
        stop = end.search(rest)
        found.append((rest[:stop.start()] if stop else rest).strip())
    return found


def _alternatives(command: str) -> list[str]:
    """`brandos studio list | status` in prose is two commands; `md\\|json` (a table cell) and `md|json` are two values."""
    parts = [p.strip() for p in command.replace("\\|", "|").split(" | ")]
    head = parts[0].rsplit(" ", 1)[0]
    commands = [parts[0], *(f"{head} {alt}" for alt in parts[1:])]
    out = []
    for c in commands:
        words = c.split(" ")
        out += [" ".join(w) for w in itertools.product(*[w.split("|") if "|" in w and "[" not in w else [w] for w in words])]
    return out


def calls_in(text: str) -> list[tuple[str, bool]]:
    """Every brandos command a Markdown text shows: (command, in a code block)."""
    blocks, prose = _blocks_and_prose(text)
    found = [(c, True) for line in blocks for c in _cut(line, BLOCK_END)]
    found += [(alt, False) for span in _spans(prose) for c in _cut(span, SPAN_END) for alt in _alternatives(c)]
    return found


def commands_in(text: str) -> list[str]:
    return [command for command, _ in calls_in(text)]


# --- checking one command ----------------------------------------------------------------------------------------

def _words(command: str) -> list[str]:
    try:
        return shlex.split(command)[1:]
    except ValueError:
        return command.split()[1:]


def _unbracket(word: str) -> str:
    """[--name NAME] and [<brand>] are shown as if given: an optional part must be real too."""
    word = word.lstrip("[")
    while word.endswith("]") and word.count("]") > word.count("["):
        word = word[:-1]
    return word


def _is_placeholder(word: str, option: argparse.Action | None) -> bool:
    if "<" in word or (word.isupper() and word.isalpha()):
        return True
    return option is not None and word == (option.metavar or "")


def _filled(words: list[str], current: argparse.ArgumentParser) -> list[str]:
    """Placeholders replaced with a value the parser accepts: the first choice after a flag with choices, else DUMMY."""
    options, out, last = _options(current), [], None
    for word in (_unbracket(w) for w in words):
        if word in ("...", ""):
            continue
        if _is_placeholder(word, last):
            out.append(str(last.choices[0]) if last is not None and last.choices else DUMMY)
        else:
            out.append(word)
        last = options.get(word.split("=")[0]) if word.startswith("-") else last if last and last.nargs == "+" else None
    return out


def problems(parser: argparse.ArgumentParser, command: str, in_block: bool = True) -> list[str]:
    """What is wrong with one documented command: an unknown subcommand or flag, or arguments the real parser
    refuses once placeholders are filled in. Empty when it is real."""
    words = [_unbracket(w) for w in _words(command)]
    current, path = parser, ["brandos"]
    while (subs := _subcommands(current)) and words and not words[0].startswith("-"):
        word = words.pop(0)
        if word not in subs:
            return [f"'{' '.join(path)} {word}' is not a command (choose from {', '.join(sorted(subs))})"]
        current, path = subs[word], [*path, word]
    if subs and not words:
        return [f"'{' '.join(path)}' needs a subcommand"]
    bad = [f"'{' '.join(path)}' has no flag {w.split('=')[0]}" for w in words
           if (FLAG.match(w) or SHORT_FLAG.match(w)) and w.split("=")[0] not in _options(current)]
    if bad or (not words and not in_block):
        return bad  # a span holding only a command's name names it; it is not a call
    argv = [*path[1:], *_filled(_words(command)[len(path) - 1:], current)]
    try:
        parser.parse_args(argv)
    except SystemExit as e:
        if e.code:  # --help exits 0
            return [f"the brandos parser refuses '{command}' (parsed as: brandos {' '.join(argv)})"]
    return []


def doc_problems(parser: argparse.ArgumentParser, text: str) -> list[str]:
    return [f"{c}: {p}" for c, in_block in calls_in(text) for p in problems(parser, c, in_block)]


def documented() -> list[tuple[str, str, bool]]:
    return [(p.relative_to(PROJECT).as_posix(), c, b) for p in DOCS for c, b in calls_in(p.read_text(encoding="utf-8"))]


# --- the docs -------------------------------------------------------------------------------------------------------

def test_docs_pages_and_changelog_exist():
    """FR-P0-15: the three Phase 0 pages and the changelog exist, and each page shows brandos commands."""
    for page in PAGES:
        assert commands_in((PROJECT / page).read_text(encoding="utf-8")), f"{page} shows no brandos command"
    changelog = (PROJECT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(r"^## \[0\.3\.0\]", changelog, re.M) and re.search(r"^## \[0\.2\.0\]", changelog, re.M)


def test_every_documented_command_is_real(parser):
    """FR-P0-15: every brandos command in README.md, CHANGELOG.md and docs/*.md is a real subcommand with real
    flags, and the parser accepts it as written, placeholders filled in."""
    found = documented()
    assert len(found) > 20, "the extractor found almost no commands; it is probably broken"
    wrong = [f"{where}: {command}: {p}" for where, command, b in found for p in problems(parser, command, b)]
    assert not wrong, "\n".join(wrong)


def test_every_command_is_documented(parser):
    """FR-P0-15: each top-level command the CLI has appears somewhere in the docs, so a new command is not left out."""
    shown = {c.split()[1] for _, c, _ in documented()}
    assert not set(_subcommands(parser)) - shown


# --- the checker itself: each blind spot planted in a small Markdown text must be found -----------------------------

@pytest.mark.parametrize("markdown, why", [
    ("Run `brandos frobnicate acme`.", "not a command"),
    ("Run `brandos brand add acme`.", "not a command"),
    ("Run `brandos review acme --colour '#1F5C4A'`.", "no flag --colour"),
    ("Run `brandos init acme [--title NAME]`.", "no flag --title"),
    ("Run `brandos studio`.", "needs a subcommand"),
    # inline commands are parsed in full
    ("Run `brandos review acme --format xml`.", "refuses"),
    ("Run `brandos review acme --format=xml`.", "refuses"),
    ("Run `brandos validate acme extra`.", "refuses"),
    ("Run `brandos approve acme`.", "refuses"),
    ("Run `brandos approve <id>`.", "refuses"),
    ("Run `brandos rollback <brand> [--force]`.", "no flag --force"),
    # short flags
    ("Run `brandos review acme -z`.", "no flag -z"),
    # a | b | c alternatives in prose, and in a table cell
    ("Use `brandos studio list | stauts | report`.", "not a command"),
    ("| `brandos review <id> [--format md\\|xml]` | |", "refuses"),
    # other fences, indented fences, <code> tags
    ("~~~bash\nbrandos frobnicate\n~~~\n", "not a command"),
    ("1. Run this:\n\n   ```bash\n   brandos review acme --colour red\n   ```\n", "no flag --colour"),
    ("Run <code>brandos review acme --format xml</code>.", "refuses"),
    # a continuation is joined, not dropped, and does not crash
    ("```bash\nbrandos review acme \\\n  --colour red\n```\n", "no flag --colour"),
    ("```bash\nbrandos init\n```\n", "refuses"),
])
def test_checker_finds_what_is_not_real(parser, markdown, why):
    found = doc_problems(parser, markdown)
    assert any(why in p for p in found), found


@pytest.mark.parametrize("markdown", [
    "Run `brandos review <brand> --pattern ID --colors HEX ... --pairs FG:BG[:use] --size WxH --engine ENGINE`.",
    "| `brandos review <id> [--colors HEX ...] [--format md\\|json]` | |",
    "Use `brandos studio list | status <run> | report <run> [--html FILE]`.",
    "Name it: `brandos review`, `brandos brand new`.",
    "```bash\nbrandos review acme \\\n  --format json > review.json  # keep it\n```\n",
    "```python\nsubprocess.run(['brandos', 'frobnicate'])\nos.system('brandos frobnicate now')\n```\n",
    "`pip install brandos` and `from brandos import service`, `brandos.toml`, `brandos-mcp`.",
])
def test_checker_accepts_real_commands(parser, markdown):
    assert doc_problems(parser, markdown) == []


def test_extractor_finds_commands_and_skips_other_names():
    text = ("Run `brandos validate`, not `brandos.toml` or `brandos-mcp`; `pip install brandos` installs it.\n"
            "```bash\n.venv/bin/brandos review acme --format json > review.json  # save it\n"
            "- run: pip install brandos   # pin it\n```\n```python\nfrom brandos import service\n```\n")
    assert commands_in(text) == ["brandos review acme --format json", "brandos validate"]
