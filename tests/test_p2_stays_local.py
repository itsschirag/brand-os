"""BR-P2-06: brand data stays in the company's repository. Nothing is uploaded and nothing auto-commits.

Brand OS reaches neither the network nor git: no module of the package imports a network or process library, or
calls os.system or os.popen. A person commits their brand files themselves.
"""
import ast
import sys
from pathlib import Path

import brandos

PACKAGE = Path(brandos.__file__).parent
BANNED_MODULES = {"subprocess", "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "requests", "httpx", "aiohttp",
                  "asyncio.subprocess", "multiprocessing", "pty", "git", "dulwich", "pygit2"}
ALLOWED_MODULES = {"urllib.parse"}   # parses a URL in models.py; it opens nothing
BANNED_CALLS = {("os", "system"), ("os", "popen"), ("os", "execv"), ("os", "execvp"), ("os", "spawnv"), ("os", "fork")}


def _under(name: str, modules: set[str]) -> bool:
    return any(name == m or name.startswith(m + ".") for m in modules)


def _banned(name: str) -> bool:
    return not _under(name, ALLOWED_MODULES) and _under(name, BANNED_MODULES)


def _problems(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            if (node.func.value.id, node.func.attr) in BANNED_CALLS:
                found.append(f"{path.relative_to(PACKAGE)}:{node.lineno} calls {node.func.value.id}.{node.func.attr}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"__import__", "exec", "eval"}:
            found.append(f"{path.relative_to(PACKAGE)}:{node.lineno} calls {node.func.id}")
        found += [f"{path.relative_to(PACKAGE)}:{node.lineno} imports {n}" for n in names if _banned(n)]
    return found


def test_brand_os_reaches_neither_the_network_nor_git():
    modules = sorted(p for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts)
    assert len(modules) > 40, "the package was not found"
    problems = [p for m in modules for p in _problems(m)]
    assert not problems, "BR-P2-06: brand data must stay local and nothing may auto-commit:\n" + "\n".join(problems)


def test_the_check_catches_what_it_bans(tmp_path, monkeypatch):
    """The scan has teeth: a planted import, an os.system call and a dynamic import are each found."""
    planted = {"a.py": "import subprocess\n", "b.py": "from urllib.request import urlopen\n",
               "c.py": "import os\nos.system('git commit -am x')\n", "d.py": "m = __import__('socket')\n",
               "ok.py": "from urllib.parse import urlsplit\nimport os\nos.path.join('a')\n"}
    for name, text in planted.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "PACKAGE", tmp_path)
    flagged = {name for name in planted if _problems(tmp_path / name)}
    assert flagged == {"a.py", "b.py", "c.py", "d.py"}
