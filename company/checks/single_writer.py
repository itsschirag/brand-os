#!/usr/bin/env python3
"""Gate single-writer (BR-P0-04, ADR-006): only allow-listed modules write files.

The allow-table below is data. The check is its generated complement: every module under brandos/ that is NOT in
the table must contain no file-writing call and must not import the store's private writers. A module in the
table may only use the primitives listed for it.

Run: .venv/bin/python company/checks/single_writer.py    Exit 0 green, 1 red with every offender listed.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PKG = ROOT / "brandos"

# Method or function names that create, change or remove files.
WRITE_CALLS = {"write_text", "write_bytes", "unlink", "mkdir", "rmdir", "touch", "rename", "replace", "symlink_to",
               "hardlink_to", "link", "remove", "rmtree", "copy", "copy2", "copyfile", "copytree", "move", "mkstemp",
               "fdopen", "chmod", "makedirs"}
# Also names of str/list/dict methods: counted only on os./shutil., or replace with one argument (Path.replace).
AMBIGUOUS = {"replace", "remove", "link", "copy", "move"}
STORE_WRITERS = {"_write", "_write_new", "_tmp", "_locked", "_snapshot", "_append_decision"}

# module -> what it may use. "*" means every primitive. Changing this table is an ADR-006 change.
ALLOW: dict[str, set[str]] = {
    "brandos/store.py": {"*"},                                    # the single writer of brand files and company.yaml
    "brandos/studio/engine.py": {"_write", "_write_new", "_locked", "open"},  # studio-runs/ only, via the store's writers
    "brandos/cli.py": {"open"},                                   # brandos studio report --html FILE
    "brandos/scaffold.py": {"*"},                                 # brandos init: non-brand files only (lane D)
}


def uses(tree: ast.AST) -> list[tuple[int, str]]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
            if name == "open":
                mode = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "mode"), None)
                if isinstance(mode, ast.Constant) and isinstance(mode.value, str) and not set(mode.value) & set("wax+"):
                    continue  # read-only open
                found.append((node.lineno, "open"))
            elif name in WRITE_CALLS:
                owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else None
                if name in AMBIGUOUS and owner not in ("os", "shutil") and not (name == "replace" and len(node.args) == 1):
                    continue  # str.replace(a, b), list.remove(x), dict.copy() and the like
                found.append((node.lineno, name))
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[-1] == "store":
            found += [(node.lineno, a.name) for a in node.names if a.name in STORE_WRITERS]
    return found


def main() -> int:
    bad = []
    files = sorted(p for p in PKG.rglob("*.py") if "__pycache__" not in p.parts)
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        allowed = ALLOW.get(rel, set())
        if "*" in allowed:
            continue
        for line, what in uses(ast.parse(path.read_text(encoding="utf-8"), rel)):
            if what not in allowed:
                bad.append(f"{rel}:{line} uses {what}, which the single-writer table does not allow it")
    if bad:
        print(f"single-writer: RED - {len(bad)} write(s) outside the allow-table")
        for line in bad:
            print(f"  {line}")
        return 1
    print(f"single-writer: green - {len(files)} modules checked, writers: {', '.join(sorted(ALLOW))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
