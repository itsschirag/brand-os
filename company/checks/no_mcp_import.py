#!/usr/bin/env python3
"""Gate no-mcp (FR-P0-01, FR-P0-02, ADR-001): the core never needs the mcp package.

1. Static: no module under brandos/ imports mcp, except brandos/adapters/** and brandos/server.py.
2. Runtime: with every `mcp` import made to fail (as in an install without the [mcp] extra), each core module,
   found by walking the package rather than from a list, imports cleanly in a fresh interpreter.

Run with the project venv from any folder: .venv/bin/python company/checks/no_mcp_import.py
Exit 0 green, 1 red with every offender listed.
"""
import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PKG = ROOT / "brandos"
ADAPTER_FILES = {"brandos/server.py"}
ADAPTER_DIRS = ("brandos/adapters/",)


def is_adapter(rel: str) -> bool:
    return rel in ADAPTER_FILES or rel.startswith(ADAPTER_DIRS)


def core_files() -> list[Path]:
    return sorted(p for p in PKG.rglob("*.py") if "__pycache__" not in p.parts and not is_adapter(p.relative_to(ROOT).as_posix()))


def static_offenders() -> list[str]:
    out = []
    for path in core_files():
        rel = path.relative_to(ROOT).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), rel)):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            if any(n == "mcp" or n.startswith("mcp.") for n in names):
                out.append(f"{rel}:{node.lineno} imports mcp")
    return out


def module_name(path: Path) -> str:
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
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


def runtime_offenders() -> list[str]:
    names = [module_name(p) for p in core_files()]
    run = subprocess.run([sys.executable, "-c", RUNNER, *names], cwd=ROOT, capture_output=True, text=True, timeout=120)
    if run.returncode == 0:
        return []
    return [line for line in (run.stdout + run.stderr).splitlines() if line.strip()]


def main() -> int:
    bad = static_offenders() + runtime_offenders()
    checked = len(core_files())
    if bad:
        print(f"no-mcp: RED - {len(bad)} problem(s) in {checked} core modules")
        for line in bad:
            print(f"  {line}")
        return 1
    print(f"no-mcp: green - {checked} core modules import without mcp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
