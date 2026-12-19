"""Lane A: the core/MCP split, the optional mcp extra, the plugin launcher and a wheel installed without -e.

FR-P0-01, FR-P0-02, FR-P0-10 (MCP side), BR-P0-01, BR-P0-02; ADR-001, ADR-003; OQ-P0-09.
"""
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import textwrap
import tomllib
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters

import brandos.adapters.mcp as adapter
from brandos import service
from brandos.models import BrandRef, Config, Thresholds
from brandos.store import Store

PROJECT = Path(__file__).resolve().parent.parent
LAUNCHER = PROJECT / "scripts" / "brandos-mcp"
PYPROJECT = tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))
PLUGIN = json.loads((PROJECT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
INSTALL_LINE = "pip install 'brandos[mcp]'"


def clean_env(**extra: str) -> dict[str, str]:
    """The caller's environment without any Brand OS setting, so a child process finds things on its own."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BRANDOS_", "CLAUDE_")) and k != "PYTHONPATH"}
    return {**env, **extra}


@pytest.fixture
def home(tmp_path):
    (tmp_path / "brands/sample").mkdir(parents=True)
    shutil.copy(PROJECT / "tests/core.yaml", tmp_path / "brands/sample/core.yaml")
    shutil.copytree(PROJECT / "rules", tmp_path / "rules")
    shutil.copytree(PROJECT / "art", tmp_path / "art")
    return tmp_path


@pytest.fixture
def store(home, monkeypatch):
    s = Store(home, brands=home / "brands")
    monkeypatch.setattr(adapter, "store", s)
    return s


# --- FR-P0-01: the server lives in the adapter; the old name is the same module ---------------------------

def test_server_is_the_adapter_module_not_a_copy():
    """A star re-export would give brandos.server its own `store`, and patching it would test the wrong object."""
    import brandos.server
    from brandos import server
    assert brandos.server is adapter and server is adapter


# --- FR-P0-02: without the mcp extra, one plain line naming the install command ---------------------------

BLOCK_MCP = {
    # pip install brandos, no extra: Python reports the missing top-level package by name.
    "not installed": "sys.modules['mcp'] = None",
    # The no-mcp gate's blocker: an ImportError that carries no module name.
    "blocked": textwrap.dedent("""
        import importlib.abc
        class NoMcp(importlib.abc.MetaPathFinder):
            def find_spec(self, name, path=None, target=None):
                if name == 'mcp' or name.startswith('mcp.'):
                    raise ImportError('blocked')
        sys.meta_path.insert(0, NoMcp())
    """),
}
START = {
    "import the adapter": "import brandos.adapters.mcp",
    "import the old name": "import brandos.server",
    "python -m brandos.server": "import runpy; runpy.run_module('brandos.server', run_name='__main__')",
    "brandos-mcp script": "from brandos.adapters.mcp import main; main()",
}


def _run_python(code: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", code], cwd=PROJECT, env=clean_env(), capture_output=True, text=True,
                          timeout=60, stdin=subprocess.DEVNULL)


@pytest.mark.parametrize("start", list(START))
@pytest.mark.parametrize("block", list(BLOCK_MCP))
def test_server_without_the_extra_exits_with_one_line(block, start):
    run = _run_python(f"import sys\n{BLOCK_MCP[block]}\n{START[start]}")
    assert run.returncode == 1 and run.stdout == ""
    lines = run.stderr.strip().splitlines()
    assert len(lines) == 1 and INSTALL_LINE in lines[0], run.stderr


def test_a_broken_mcp_shows_the_real_error_not_the_install_line():
    """mcp installed but one of its own dependencies missing: telling the person to install mcp would mislead."""
    run = _run_python("import sys\nsys.modules['anyio'] = None\nimport brandos.adapters.mcp")
    assert run.returncode == 1 and INSTALL_LINE not in run.stderr and "anyio" in run.stderr


def test_mcp_is_only_an_optional_extra():
    project = PYPROJECT["project"]
    def names(reqs):
        return {r.split("[")[0].split(">")[0].split("<")[0].split("=")[0].strip() for r in reqs}
    assert "mcp" not in names(project["dependencies"])
    extras = project["optional-dependencies"]
    assert [e for e, reqs in extras.items() if "mcp" in names(reqs)] == ["mcp"]
    assert "brandos[mcp]" in extras["dev"]  # the test suite needs the server


def test_every_package_and_script_is_shipped():
    """A sub-package missing from pyproject.toml's list is left out of the wheel (spec hazard: brandos.adapters)."""
    listed = set(PYPROJECT["tool"]["setuptools"]["packages"])
    source = {".".join(p.parent.relative_to(PROJECT).parts) for p in (PROJECT / "brandos").rglob("__init__.py")
              if "__pycache__" not in p.parts}
    assert source <= listed, source - listed
    for name, target in PYPROJECT["project"]["scripts"].items():
        module, func = target.split(":")
        assert callable(getattr(__import__(module, fromlist=[func]), func)), name
    assert PYPROJECT["project"]["scripts"]["brandos-mcp"] == "brandos.adapters.mcp:main"


def test_versions_agree():
    assert PYPROJECT["project"]["version"] == PLUGIN["version"] == adapter.VERSION


# --- FR-P0-10: results about one brand name the brand, the version read and the lineage ------------------

def _four_results():
    return {
        "get_brand": adapter.get_brand("sample"),
        "get_brand colors": adapter.get_brand("sample", "colors"),
        "get_brand decisions": adapter.get_brand("sample", "decisions"),
        "get_tokens": adapter.get_tokens("sample"),
        "check_palette": adapter.check_palette("sample"),
        "check_design": adapter.check_design("sample", colors=["#1F5C4A"]),
    }


def test_brand_results_carry_lineage(store):
    version = store.core("sample").version
    for name, out in _four_results().items():
        assert (out["brand"], out["version"], out["lineage"]) == ("sample", version, [{"id": "sample", "version": version}]), name


def test_lineage_is_passed_on_whole_and_child_first(store, monkeypatch):
    """A sub-brand's chain reaches the agent as the store gives it; resolution itself is the store's (lane C)."""
    chain = [BrandRef(id="sample", version="1.0"), BrandRef(id="parent", version="3.2"), BrandRef(id="root", version="7.0")]
    monkeypatch.setattr(store, "lineage", lambda brand: chain)
    for name, out in _four_results().items():
        assert out["lineage"] == [r.model_dump() for r in chain], name


# What the tools returned for tests/core.yaml before the split (brandos/server.py at 0c8c5a4), copied verbatim.
BEFORE_SPLIT = {
    "get_tokens": {"brand": "sample", "version": "1.0", "tokens": {
        "color": {"lead": {"$type": "color", "$value": "#1F5C4A", "$description": "lead, locked"},
                  "glow": {"$type": "color", "$value": "#E8A33D", "$description": "support, flexible"},
                  "ink": {"$type": "color", "$value": "#1C1B19", "$description": "neutral, flexible"},
                  "paper": {"$type": "color", "$value": "#FAF6EE", "$description": "neutral, flexible"},
                  "alert": {"$type": "color", "$value": "#B3261E", "$description": "functional, flexible"}},
        "font": {"display": {"$type": "fontFamily", "$value": "Fraunces"}, "body": {"$type": "fontFamily", "$value": "Inter"}}}},
    "check_palette": {"passed": True, "findings": [
        {"severity": "warning", "rule": "not-color-alone",
         "message": "lead and alert look alike with protanopia (distance 6.4); add a label, icon or shape"}]},
    "check_design": {"passed": False, "findings": [
        {"severity": "error", "rule": "use-approved-values", "message": "#123456 is not in the brand; nearest is 'ink' #1C1B19"},
        {"severity": "error", "rule": "readable-contrast", "message": "#E8A33D on #FAF6EE: contrast 2.00:1, needs 4.5:1 for text"},
        {"severity": "error", "rule": "use-approved-values", "message": "font 'Comic Sans' is not in the brand; approved: Fraunces, Inter"}],
        "version": "1.0", "not_checked": "color-blind confusion, layout, imagery, wording and anything you did not pass in"},
}
ADDED = {"get_tokens": {"lineage"}, "check_palette": {"brand", "version", "lineage"}, "check_design": {"brand", "lineage"}}


def test_existing_outputs_are_unchanged_apart_from_lineage(store):
    """Additive only (CR-3): every key a tool returned before the split keeps its exact value; only FR-P0-10's keys
    are new."""
    now = {"get_tokens": adapter.get_tokens("sample"), "check_palette": adapter.check_palette("sample"),
           "check_design": adapter.check_design("sample", colors=["#123456"], fonts=["Comic Sans"],
                                                pairs=[adapter.PairIn(foreground="#E8A33D", background="#FAF6EE")])}
    for name, out in now.items():
        assert out.keys() - BEFORE_SPLIT[name].keys() == ADDED[name], name
        assert {k: v for k, v in out.items() if k not in ADDED[name]} == BEFORE_SPLIT[name], name
    core = store.core("sample").model_dump()
    assert {k: v for k, v in adapter.get_brand("sample").items() if k not in {"brand", "lineage"}} == core


# --- BR-P0-02, ADR-005: one settings object and one check function, however a check is reached ------------

class SettingsStore(Store):
    SETTINGS = Config(thresholds=Thresholds(cvd_distance=9.5))

    @property
    def config(self) -> Config:
        return self.SETTINGS


def test_checks_get_the_stores_settings(home, monkeypatch):
    seen = []
    for name in ("check_core", "run_design_checks"):
        real = getattr(service, name)

        def spy(*args, _real=real, **kwargs):
            seen.append(args[-1] if "config" not in kwargs else kwargs["config"])
            return _real(*args, **kwargs)
        monkeypatch.setattr(service, name, spy)
    monkeypatch.setattr(adapter, "store", SettingsStore(home, brands=home / "brands"))
    adapter.check_palette("sample")
    adapter.check_design("sample", colors=["#123456"])
    assert len(seen) == 2 and all(c is SettingsStore.SETTINGS for c in seen)


def test_company_settings_reach_the_mcp_checks(home, monkeypatch):
    """BR-P0-02 with the real config.py: brandos.toml read once by the store changes what the MCP tools report."""
    root = home / "company"
    shutil.copytree(home / "brands", root / "brands")
    (root / "brandos.toml").write_text('schema_version = 1\n[rules]\noff = ["use-approved-values"]\n'
                                       '[thresholds.contrast]\ntext = 10.0\n', encoding="utf-8")
    monkeypatch.setattr(adapter, "store", Store(home, company=root))
    palette = adapter.check_palette("sample")
    assert not palette["passed"] and {"lead on paper", "paper on lead"} <= {
        f["message"].split(":")[0] for f in palette["findings"] if f["rule"] == "readable-contrast"}
    design = adapter.check_design("sample", colors=["#123456"], fonts=["Comic Sans"])
    assert design["passed"] and not [f for f in design["findings"] if f["rule"] == "use-approved-values"]


def test_check_design_and_review_design_give_the_same_findings(store):
    pairs = [adapter.PairIn(foreground="#E8A33D", background="#FAF6EE")]
    checked = adapter.check_design("sample", colors=["#123456"], pairs=pairs, fonts=["Comic Sans"])
    reviewed = adapter.review_design("sample", colors=["#123456"], pairs=pairs, fonts=["Comic Sans"])
    assert checked["findings"] and checked["findings"] == reviewed["code_findings"]


def test_bad_pairs_are_named_by_position(store):
    from mcp.server.mcpserver.exceptions import ToolError
    good = adapter.PairIn(foreground="#000000", background="#FFFFFF")
    with pytest.raises(ToolError, match=r"pairs\[1\].*; pairs\[2\]"):
        adapter.check_design("sample", pairs=[good, adapter.PairIn(foreground="blue", background="#fff"),
                                              adapter.PairIn(foreground="#fff", background="nope")])


# --- the plugin launcher (scripts/brandos-mcp, ADR-001, ADR-003) ------------------------------------------

def _bash(script: str, env: dict[str, str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", script], env=env, cwd=cwd, capture_output=True, text=True, timeout=60)


def _want(root: Path) -> str:
    run = _bash(f'source "{LAUNCHER}"; want', clean_env(CLAUDE_PLUGIN_ROOT=str(root)))
    assert run.returncode == 0, run.stderr
    return run.stdout


def test_launcher_rebuilds_on_any_module_change(tmp_path):
    """The old stamp hashed only brandos/*.py, so a change in brandos/adapters/ never reached the plugin's venv."""
    root = tmp_path / "plugin"
    (root / "brandos" / "adapters").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\n")
    (root / "brandos" / "store.py").write_text("x = 1\n")
    nested = root / "brandos" / "adapters" / "mcp.py"
    nested.write_text("y = 1\n")
    first = _want(root)
    (root / "brandos" / "adapters" / "__pycache__").mkdir()
    (root / "brandos" / "adapters" / "__pycache__" / "mcp.cpython-314.pyc").write_text("cache")
    assert _want(root) == first                                   # caches do not force a rebuild
    nested.write_text("y = 2\n")
    assert _want(root) != first
    nested.write_text("y = 1\n")
    assert _want(root) == first
    nested.rename(nested.with_name("server.py"))                  # same bytes, new name
    assert _want(root) != first
    (root / "pyproject.toml").write_text("[project]\nname = 'x'\n")
    assert _want(root) != first


def _fake_bin(folder: Path, name: str, body: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(f"#!/usr/bin/env bash\n{body}\n")
    (folder / name).chmod(0o755)


@pytest.mark.parametrize("installer", ["uv", "pip"])
def test_launcher_installs_the_mcp_extra_not_editable(tmp_path, installer):
    """The plugin's venv gets brandos[mcp]: without the extra the server would exit at start-up (FR-P0-02)."""
    fake, log, root = tmp_path / "bin", tmp_path / "calls.log", tmp_path / "plugin"
    root.mkdir()
    logger = f'echo "$0 $*" >> "{log}"'
    if installer == "uv":
        _fake_bin(fake, "uv", logger)
    else:  # no uv: the launcher finds a Python 3.11+, makes a venv with it and runs pip from that venv
        python = f'{logger}\nif [ "$1" = -m ] && [ "$2" = venv ]; then mkdir -p "$3/bin"; ' \
                 f'printf \'#!/usr/bin/env bash\\n{logger}\\n\' > "$3/bin/python"; chmod +x "$3/bin/python"; fi'
        for name in ("python3.14", "python3.13", "python3.12", "python3.11", "python3"):
            _fake_bin(fake, name, python)
    (tmp_path / "tmp").mkdir()
    env = clean_env(CLAUDE_PLUGIN_ROOT=str(root), CLAUDE_PLUGIN_DATA=str(tmp_path / "data"), PATH=f"{fake}:/usr/bin:/bin",
                    TMPDIR=str(tmp_path / "tmp"))
    run = _bash(f'source "{LAUNCHER}"; build', env)
    assert run.returncode == 0, run.stderr
    installs = [line for line in log.read_text().splitlines() if " install " in f"{line} "]
    assert len(installs) == 1 and installs[0].endswith("[mcp]") and " -e " not in installs[0], installs
    built_from = Path(installs[0].rsplit(" ", 1)[1].removesuffix("[mcp]"))
    assert built_from.parent == tmp_path / "tmp" and not built_from.exists()  # a temp copy, removed afterwards


def _copy_tracked(dest: Path) -> Path:
    """The repo's tracked files that a build reads, copied to dest."""
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "pyproject.toml", "brandos", "rules", "art",
                            "studio", "brands/sample"], cwd=PROJECT, capture_output=True, text=True, check=True).stdout.split()
    for rel in files:
        if (PROJECT / rel).is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(PROJECT / rel, dest / rel)
    return dest


def _venv_with_our_deps(venv: Path) -> Path:
    """A fresh venv that sees this interpreter's packages as a plain path: their .pth files (including the editable
    install of this checkout) are not processed, so `brandos` can only come from what is installed into it."""
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True, timeout=120)
    site = subprocess.run([venv / "bin" / "python", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                          capture_output=True, text=True, check=True).stdout.strip()
    Path(site, "deps.pth").write_text(sysconfig.get_path("purelib") + "\n")
    return Path(site)


def test_launcher_rebuild_drops_deleted_files(tmp_path):
    """An update that deletes a module or a rule file must not leave it installed. Building in the plugin folder
    did: setuptools reused build/lib from the first build. The launcher builds from a clean temp copy."""
    root = _copy_tracked(tmp_path / "plugin")
    fake, data = tmp_path / "bin", tmp_path / "data"
    # uv stand-in: a real venv and a real non-editable pip install of what the launcher asks for, offline.
    helper = tmp_path / "fake_uv.py"
    helper.write_text(textwrap.dedent(f"""
        import subprocess, sys
        args = sys.argv[1:]
        if args[0] == "venv":
            venv = args[-1]
            subprocess.run([sys.executable, "-m", "venv", "--without-pip", venv], check=True)
            site = subprocess.run([venv + "/bin/python", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                                  capture_output=True, text=True, check=True).stdout.strip()
            open(site + "/deps.pth", "w").write({sysconfig.get_path("purelib")!r} + "\\n")
        else:
            python = args[args.index("--python") + 1]
            subprocess.run([sys.executable, "-m", "pip", "--python", python, "install", "--no-deps", "--no-build-isolation",
                            "-q", args[-1]], check=True)
    """))
    _fake_bin(fake, "uv", f'exec "{sys.executable}" "{helper}" "$@"')
    (tmp_path / "tmp").mkdir()
    env = clean_env(CLAUDE_PLUGIN_ROOT=str(root), CLAUDE_PLUGIN_DATA=str(data), PATH=f"{fake}:{os.environ['PATH']}",
                    TMPDIR=str(tmp_path / "tmp"))
    gone = ("brandos/studio/dashboard.py", "rules/art.yaml")
    installed = ("brandos/studio/dashboard.py", "brandos/_data/rules/art.yaml")

    def build() -> Path:
        run = _bash(f'source "{LAUNCHER}"; build', env)
        assert run.returncode == 0, run.stderr
        assert not (root / "build").exists() and not list(root.glob("*.egg-info"))  # the plugin folder stays clean
        assert list((tmp_path / "tmp").iterdir()) == []
        return Path(subprocess.run([data / "venv" / "bin" / "python", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                                   capture_output=True, text=True, check=True).stdout.strip())

    site = build()
    assert all((site / rel).is_file() for rel in installed)
    for rel in gone:
        (root / rel).unlink()
    site = build()
    assert not [rel for rel in installed if (site / rel).exists()]
    record = next(site.glob("brandos-*.dist-info")).joinpath("RECORD").read_text()
    assert not [rel for rel in installed if rel in record]  # not in the wheel either


@pytest.fixture
def launch(tmp_path):
    """Run the real launcher as the plugin would, with a ready venv whose brandos-mcp reports where it started."""
    data, workdir = tmp_path / "data", tmp_path / "elsewhere"
    workdir.mkdir()
    venv_bin = data / "venv" / "bin"
    venv_bin.mkdir(parents=True)
    (venv_bin / "python").symlink_to(sys.executable)
    probe = ("import json, os; from brandos.store import Store; "
             "print(json.dumps({'cwd': os.getcwd(), 'brands': str(Store().brands_dir), 'env': os.environ.get('BRANDOS_BRANDS')}))")
    _fake_bin(venv_bin, "brandos-mcp", f'exec "{sys.executable}" -c "{probe}"')
    (data / "venv" / ".installed-from").write_text(_want(PROJECT))

    def run(project: str | Path | None, warnings: int = 0) -> dict:
        """project fills ${CLAUDE_PROJECT_DIR} in plugin.json; None leaves the variable out."""
        server = PLUGIN["mcpServers"]["brand-os"]
        env = {k: v.replace("${CLAUDE_PROJECT_DIR}", str(project)).replace("${CLAUDE_PLUGIN_ROOT}", str(PROJECT))
               for k, v in server.get("env", {}).items() if project is not None or "${CLAUDE_PROJECT_DIR}" not in v}
        env = clean_env(CLAUDE_PLUGIN_ROOT=str(PROJECT), CLAUDE_PLUGIN_DATA=str(data), PYTHONPATH=str(PROJECT), **env)
        command = server["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(PROJECT))
        done = subprocess.run([command, *server["args"]], env=env, cwd=workdir, capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stderr
        lines = done.stderr.splitlines()
        assert len(lines) == warnings and all(line.startswith("Brand OS: ") for line in lines), done.stderr
        return {**json.loads(done.stdout), "stderr": done.stderr}
    run.workdir = workdir
    return run


def test_plugin_starts_the_server_in_the_project_folder(tmp_path, launch):
    """ADR-003: the plugin no longer pins BRANDOS_BRANDS, so the store's lookup runs from the project folder. A
    .brand-os/brands in a parent of the project is found; with BRANDOS_BRANDS pinned to the project it was not."""
    project = tmp_path / "work" / "site"
    project.mkdir(parents=True)
    (tmp_path / "work" / ".brand-os" / "brands").mkdir(parents=True)
    seen = launch(project)
    assert seen == {"cwd": str(project), "brands": str(tmp_path / "work" / ".brand-os" / "brands"), "env": None, "stderr": ""}


def test_plugin_project_without_brands_uses_its_own_folder(tmp_path, launch):
    """Unchanged for a plain project: ./.brand-os/brands in the project folder (BRANDOS_PROJECT)."""
    project = tmp_path / "site"
    project.mkdir()
    assert launch(project)["brands"] == str(project / ".brand-os" / "brands")


def _locked_folder(tmp_path: Path) -> str:
    folder = tmp_path / "locked"
    folder.mkdir(mode=0)
    return str(folder)


NO_PROJECT = {
    "unset": lambda tmp: None,
    "empty": lambda tmp: "",
    "not filled in": lambda tmp: "${CLAUDE_PROJECT_DIR}",
    "a file": lambda tmp: str((tmp / "file.txt").resolve()) if (tmp / "file.txt").write_text("x") else "",
    "missing": lambda tmp: str(tmp / "nowhere"),
    "cannot open": _locked_folder,
}


@pytest.mark.parametrize("case", list(NO_PROJECT))
def test_plugin_without_a_usable_project_folder_warns_and_starts(tmp_path, launch, case):
    """CEO decision: never refuse to start. One warning line, then the current folder, as before the change."""
    if case == "cannot open" and os.geteuid() == 0:
        pytest.skip("root can open any folder")
    seen = launch(NO_PROJECT[case](tmp_path), warnings=1)
    assert seen["cwd"] == str(launch.workdir) and seen["brands"] == str(launch.workdir / ".brand-os" / "brands")


# --- FR-P0-02, OQ-P0-09: a wheel installed without -e finds its rules, art, studio data and sample ---------

@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    """Build a wheel from a copy of the repo's tracked files and install it, without -e, into a fresh venv whose only
    other packages are the dependencies already in this test's interpreter (no network for dependencies)."""
    tmp = tmp_path_factory.mktemp("wheel")
    src = _copy_tracked(tmp / "src")
    # setuptools comes from the dev extra, so the build needs no network.
    build = subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "-q", "-w", str(tmp / "dist"),
                            f"{src}/"], env=clean_env(), capture_output=True, text=True, timeout=300)
    assert build.returncode == 0, build.stderr
    venv = tmp / "venv"
    _venv_with_our_deps(venv)
    python = venv / "bin" / "python"
    wheel = next((tmp / "dist").glob("brandos-*.whl"))
    install = subprocess.run([sys.executable, "-m", "pip", "--python", str(python), "install", "--no-deps", "-q", str(wheel)],
                             env=clean_env(), capture_output=True, text=True, timeout=300)
    assert install.returncode == 0, install.stderr
    return venv


def test_wheel_runs_validate_from_an_empty_folder(installed, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    run = subprocess.run([installed / "bin" / "brandos", "validate", "sample"], cwd=empty, env=clean_env(HOME=str(tmp_path)),
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "core.yaml is valid" in run.stdout and "conflicts loaded" in run.stdout
    where = subprocess.run([installed / "bin" / "python", "-c", "import brandos.home as h; print(h.program_home())"],
                           cwd=empty, env=clean_env(), capture_output=True, text=True, check=True).stdout.strip()
    assert Path(where).is_relative_to(installed) and Path(where).name == "_data"


def test_wheel_serves_the_tools_over_stdio(installed, tmp_path):
    async def session():
        params = StdioServerParameters(command=str(installed / "bin" / "brandos-mcp"), args=[], cwd=str(tmp_path),
                                       env=clean_env(HOME=str(tmp_path)))
        async with Client(params) as c:
            assert len((await c.list_tools()).tools) == 24
            tokens = (await c.call_tool("get_tokens", {"brand": "sample"})).structured_content
            assert tokens["lineage"] == [{"id": "sample", "version": tokens["version"]}]
    anyio.run(session)
