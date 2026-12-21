#!/usr/bin/env python3
"""Gate single-writer (BR-P0-04, ADR-006): only allow-listed modules write files, and only with what is listed.

The allow-table below is data. The check is its generated complement: every module under brandos/ that is NOT in
the table must hold no file-writing idiom, and a module in the table may only use the idioms listed for it.

Idioms are found by name resolution, not text: `import shutil as sh` then `sh.copy`, `from os import remove`,
`from . import store` then `store._write`, any store private writer on any receiver, os.system / os.popen /
os.spawn* / os.exec*, anything from subprocess, tempfile or shutil, Path write methods on any receiver, open() in a
writing or unknown mode, and getattr(x, "<write method>").

Run: .venv/bin/python company/checks/single_writer.py [--root DIR]    Exit 0 green, 1 red with every offender listed.
"""
import argparse
import ast
import sys
from pathlib import Path

# Path / file-object methods that only ever write: flagged on any receiver.
METHODS = {"write_text", "write_bytes", "unlink", "mkdir", "rmdir", "touch", "rename", "symlink_to", "hardlink_to",
           "chmod", "lchmod", "makedirs", "mkstemp", "mkdtemp"}
# os functions that change the file system.
OS_WRITES = {"remove", "unlink", "rename", "renames", "replace", "link", "symlink", "mkdir", "makedirs", "rmdir",
             "removedirs", "chmod", "chown", "fdopen", "write", "truncate", "ftruncate", "mkfifo", "utime", "open",
             "system", "popen"}
WHOLE_MODULES = ("subprocess", "tempfile", "shutil")
STORE_WRITERS = {"_write", "_write_new", "_tmp", "_locked", "_snapshot", "_append_decision", "_append_entry", "_stage_files"}

# module -> idioms it may use. Changing this table is an ADR-006 change.
# open:<mode> is open() with that constant mode; a store writer is named as itself.
ALLOW: dict[str, set[str]] = {
    "brandos/store.py": {"*"},                                                   # the single writer
    "brandos/studio/engine.py": {"_write", "_write_new", "_locked", "open:a"},  # studio-runs/ via the store's writers
    "brandos/cli.py": {"open:w"},                                                # brandos studio report --html FILE
    "brandos/scaffold.py": {"write_text", "mkdir"},                             # brandos init: non-brand files (lane D)
}


def package_of(rel: str) -> list[str]:
    parts = Path(rel).with_suffix("").parts
    return list(parts[:-1]) if parts[-1] != "__init__" else list(parts[:-1])


def absolute(rel: str, level: int, module: str | None) -> str:
    if not level:
        return module or ""
    base = package_of(rel)[: len(package_of(rel)) - (level - 1)] if level > 1 else package_of(rel)
    return ".".join([*base, *([module] if module else [])])


def aliases(tree: ast.AST, rel: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            base = absolute(rel, node.level, node.module)
            for a in node.names:
                out[a.asname or a.name] = f"{base}.{a.name}" if base else a.name
    return out


def qualify(node: ast.AST, names: dict[str, str]) -> str | None:
    if isinstance(node, ast.Name):
        return names.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        base = qualify(node.value, names)
        return f"{base or '?'}.{node.attr}"
    if isinstance(node, ast.Call):
        return "?"
    return None


def banned(q: str) -> str | None:
    """The idiom a fully qualified name stands for, or None."""
    parts = q.split(".")
    if parts[-1] in STORE_WRITERS:
        return parts[-1]
    if parts[0] in WHOLE_MODULES and len(parts) > 1:
        return q
    if parts[0] == "os" and len(parts) == 2 and (parts[1] in OS_WRITES or parts[1].startswith(("spawn", "exec"))):
        return q
    return None


def open_mode(call: ast.Call, index: int = 1) -> str:
    mode = call.args[index] if len(call.args) > index else next((k.value for k in call.keywords if k.arg == "mode"), None)
    if mode is None:
        return "r"
    if isinstance(mode, ast.Constant) and isinstance(mode.value, str):
        return mode.value
    return "?"


def uses(tree: ast.AST, rel: str) -> list[tuple[int, str]]:
    names = aliases(tree, rel)
    found: set[tuple[int, str]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = absolute(rel, node.level, node.module)
            for a in node.names:
                if what := banned(f"{base}.{a.name}" if base else a.name):
                    found.add((node.lineno, what))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names:
            if what := banned(names[node.id]):
                found.add((node.lineno, what))
        elif isinstance(node, ast.Attribute):
            q = qualify(node, names) or ""
            if what := banned(q):
                found.add((node.lineno, what))
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        q = qualify(f, names) or ""
        if q in ("open", "io.open", "codecs.open") or (isinstance(f, ast.Attribute) and f.attr == "open" and q != "os.open"):
            mode = open_mode(node, 1 if q in ("open", "io.open", "codecs.open") else 0)  # Path.open(mode)
            if mode == "?" or set(mode) & set("wax+"):
                found.add((node.lineno, f"open:{mode}"))
        elif isinstance(f, ast.Attribute) and f.attr in METHODS:
            found.add((node.lineno, f.attr))
        elif isinstance(f, ast.Attribute) and f.attr == "replace" and len(node.args) == 1 and not node.keywords:
            found.add((node.lineno, "replace"))  # Path.replace(target); str.replace takes two arguments
        elif q in ("getattr", "builtins.getattr") and len(node.args) > 1:
            attr = node.args[1]
            if isinstance(attr, ast.Constant) and isinstance(attr.value, str) and (
                    attr.value in METHODS | STORE_WRITERS | OS_WRITES | {"replace", "copy", "move", "open"}):
                found.add((node.lineno, f"getattr:{attr.value}"))
    return sorted(found)


def check(root: Path) -> tuple[list[str], int]:
    bad = []
    files = sorted(p for p in (root / "brandos").rglob("*.py") if "__pycache__" not in p.parts)
    for path in files:
        rel = path.relative_to(root).as_posix()
        allowed = ALLOW.get(rel, set())
        if "*" in allowed:
            continue
        for line, what in uses(ast.parse(path.read_text(encoding="utf-8"), rel), rel):
            if what not in allowed:
                bad.append(f"{rel}:{line} uses {what}, which the single-writer table does not allow it")
    return bad, len(files)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent.parent)
    root = ap.parse_args(argv).root.resolve()
    bad, n = check(root)
    if bad:
        print(f"single-writer: RED - {len(bad)} write(s) outside the allow-table")
        for line in bad:
            print(f"  {line}")
        return 1
    print(f"single-writer: green - {n} modules checked, writers: {', '.join(sorted(ALLOW))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
