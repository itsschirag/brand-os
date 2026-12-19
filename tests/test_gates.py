"""The gate scripts go red on every idiom they claim to catch (CR-2 Amendment 1, audit findings 1 and 2).

Integrator-owned and frozen. Each case plants one violation in a temp copy of brandos/ and runs the real script
against it with --root, so a false green in a gate is a red test here.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
SINGLE_WRITER = PROJECT / "company" / "checks" / "single_writer.py"
NO_MCP = PROJECT / "company" / "checks" / "no_mcp_import.py"


@pytest.fixture
def tree(tmp_path):
    shutil.copytree(PROJECT / "brandos", tmp_path / "brandos", ignore=shutil.ignore_patterns("__pycache__"))
    return tmp_path


def run(script: Path, root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), "--root", str(root), *extra], capture_output=True, text=True,
                          timeout=120)


def plant(root: Path, rel: str, code: str) -> None:
    path = root / rel
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    path.write_text(old + "\n\n" + code + "\n", encoding="utf-8")


def test_both_gates_green_on_the_real_tree(tree):
    assert run(SINGLE_WRITER, tree).returncode == 0
    assert run(NO_MCP, tree).returncode == 0


WRITES = {
    "import-alias": "import shutil as sh\n\ndef _p(a, b):\n    sh.copy(a, b)",
    "from-import-shutil": "from shutil import copy\n\ndef _p(a, b):\n    copy(a, b)",
    "from-import-os": "from os import remove\n\ndef _p(p):\n    remove(p)",
    "store-module-attribute": "from . import store\n\ndef _p(p, d):\n    store._write(p, d)",
    "store-writer-any-receiver": "def _p(s, p, d):\n    s._write_new(p, d)",
    "os-system": "import os\n\ndef _p():\n    os.system('touch x')",
    "subprocess": "import subprocess\n\ndef _p():\n    subprocess.run(['touch', 'x'])",
    "tempfile": "import tempfile\n\ndef _p():\n    tempfile.NamedTemporaryFile(delete=False)",
    "getattr-write-method": "def _p(path):\n    getattr(path, 'write_text')('x')",
    "path-open-write": "def _p(path):\n    path.open('w').write('x')",
    "open-unknown-mode": "def _p(path, mode):\n    open(path, mode)",
    "aliased-os-reference": "import os as o\n\ndef _p(p):\n    f = o.unlink\n    f(p)",
}


@pytest.mark.parametrize("code", list(WRITES.values()), ids=list(WRITES))
def test_single_writer_catches_each_idiom(tree, code):
    plant(tree, "brandos/review.py", code)
    result = run(SINGLE_WRITER, tree)
    assert result.returncode == 1, result.stdout
    assert "brandos/review.py" in result.stdout


@pytest.mark.parametrize("rel,code", [
    ("brandos/cli.py", "def _p(path):\n    open(path, 'a')"),                         # cli may only open(..., 'w')
    ("brandos/scaffold.py", "import shutil\n\ndef _p(a, b):\n    shutil.copy(a, b)"),   # scaffold: write_text, mkdir
    ("brandos/studio/engine.py", "def _p(p):\n    p.unlink()"),                         # engine: store writers, append
])
def test_single_writer_allowances_are_narrow(tree, rel, code):
    plant(tree, rel, code)
    assert run(SINGLE_WRITER, tree).returncode == 1


IMPORTS = {
    "absolute-server": ("brandos/review.py", "import brandos.server"),
    "from-package-server": ("brandos/review.py", "from brandos import server"),
    "absolute-adapters": ("brandos/review.py", "from brandos.adapters import mcp as m"),
    "relative-server": ("brandos/review.py", "from . import server"),
    "relative-server-member": ("brandos/review.py", "from .server import mcp"),
    "relative-adapters": ("brandos/review.py", "from .adapters.mcp import main"),
    "parent-relative-server": ("brandos/studio/dashboard.py", "from .. import server"),
    "import-module-mcp": ("brandos/review.py", "import importlib\nimportlib.import_module('mcp.server')"),
    "import-module-relative": ("brandos/review.py", "import importlib\nimportlib.import_module('.server', 'brandos')"),
    "dunder-import-mcp": ("brandos/review.py", "__import__('mcp')"),
    "plain-mcp": ("brandos/review.py", "import mcp"),
}


@pytest.mark.parametrize("rel,code", list(IMPORTS.values()), ids=list(IMPORTS))
def test_no_mcp_catches_each_static_idiom(tree, rel, code):
    plant(tree, rel, code)
    result = run(NO_MCP, tree, "--static-only")
    assert result.returncode == 1, result.stdout
    assert rel in result.stdout


def test_no_mcp_runtime_catches_a_hidden_import(tree):
    plant(tree, "brandos/review.py", "import importlib\n_name = 'm' + 'cp'\nimportlib.import_module(_name)")
    result = run(NO_MCP, tree)
    assert result.returncode == 1 and "brandos.review" in result.stdout
