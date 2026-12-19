#!/usr/bin/env python3
"""Gate no-mcp (FR-P0-01, FR-P0-02, ADR-001): the core never needs the mcp package.

1. Static: no module under brandos/ outside brandos/adapters/** and brandos/server.py imports mcp, brandos.server or
   brandos.adapters, whether absolute (`import brandos.server`, `from brandos import server`) or relative
   (`from . import server`, `from .adapters.mcp import x`, `from .. import server`), nor names one of them in a
   string literal passed to importlib.import_module() or __import__().
2. Runtime: with every `mcp` import made to fail (as in an install without the [mcp] extra), each core module,
   found by walking the package rather than from a list, imports cleanly in a fresh interpreter.

Run: .venv/bin/python company/checks/no_mcp_import.py [--root DIR]    Exit 0 green, 1 red with every offender listed.
"""
import argparse
import ast
import subprocess
import sys
from pathlib import Path

ADAPTER_FILES = {"brandos/server.py"}
ADAPTER_DIRS = ("brandos/adapters/",)


def is_adapter(rel: str) -> bool:
    return rel in ADAPTER_FILES or rel.startswith(ADAPTER_DIRS)


def forbidden(name: str) -> bool:
    return any(name == m or name.startswith(m + ".") for m in ("mcp", "brandos.server", "brandos.adapters"))


def core_files(root: Path) -> list[Path]:
    return sorted(p for p in (root / "brandos").rglob("*.py")
                  if "__pycache__" not in p.parts and not is_adapter(p.relative_to(root).as_posix()))


def package_of(rel: str) -> list[str]:
    return list(Path(rel).with_suffix("").parts[:-1])


def absolute(rel: str, level: int, module: str | None) -> str:
    if not level:
        return module or ""
    pkg = package_of(rel)
    base = pkg[: len(pkg) - (level - 1)]
    return ".".join([*base, *([module] if module else [])])


def static_offenders(root: Path) -> list[str]:
    out = []
    for path in core_files(root):
        rel = path.relative_to(root).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), rel)):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = absolute(rel, node.level, node.module)
                names = [base, *(f"{base}.{a.name}" if base else a.name for a in node.names)]
            elif isinstance(node, ast.Call) and node.args:
                f = node.func
                fname = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
                arg = node.args[0]
                if fname in ("import_module", "__import__") and isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    target = arg.value
                    if target.startswith("."):
                        level = len(target) - len(target.lstrip("."))
                        target = absolute(rel, level, target.lstrip(".") or None)
                    names = [target]
            if bad := [n for n in names if forbidden(n)]:
                out.append(f"{rel}:{node.lineno} imports {bad[0]}")
    return out


def module_name(root: Path, path: Path) -> str:
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


RUNNER = r"""
import importlib, importlib.abc, sys
class NoMcp(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name == "mcp" or name.startswith("mcp."):
            raise ImportError("No module named 'mcp' (blocked by the no-mcp gate)")
        return None
sys.meta_path.insert(0, NoMcp())
bad = []
for name in sys.argv[1:]:
    try:
        importlib.import_module(name)
    except BaseException as e:
        bad.append(f"{name}: {type(e).__name__}: {e}")
print("\n".join(bad))
sys.exit(1 if bad else 0)
"""


def runtime_offenders(root: Path) -> list[str]:
    names = [module_name(root, p) for p in core_files(root)]
    run = subprocess.run([sys.executable, "-c", RUNNER, *names], cwd=root, capture_output=True, text=True, timeout=120)
    if run.returncode == 0:
        return []
    return [line for line in (run.stdout + run.stderr).splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent.parent)
    ap.add_argument("--static-only", action="store_true", help="skip the import run (for planted-violation tests)")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    bad = static_offenders(root) + ([] if args.static_only else runtime_offenders(root))
    checked = len(core_files(root))
    if bad:
        print(f"no-mcp: RED - {len(bad)} problem(s) in {checked} core modules")
        for line in bad:
            print(f"  {line}")
        return 1
    print(f"no-mcp: green - {checked} core modules import without mcp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
