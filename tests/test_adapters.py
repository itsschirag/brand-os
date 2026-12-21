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
from brandos.models import STEP_ORDER, BrandRef, Config, Thresholds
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
    """Phase 2 exit: brandos.__version__ (what Store.basis records), pyproject, the plugin and the adapter agree."""
    import brandos
    assert PYPROJECT["project"]["version"] == PLUGIN["version"] == adapter.VERSION == brandos.__version__ == "0.5.0"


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
                            "studio", "builder", "brands/sample"], cwd=PROJECT, capture_output=True, text=True, check=True).stdout.split()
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
            assert len((await c.list_tools()).tools) == 42
            tokens = (await c.call_tool("get_tokens", {"brand": "sample"})).structured_content
            assert tokens["lineage"] == [{"id": "sample", "version": tokens["version"]}]
    anyio.run(session)


# --- FR-BB-14, BR-BB-01: the Brand Builder's MCP tools (lane E, Phase 0.5) ---------------------------------------

# The connector contract (spec Part 2): each tool's parameters in order, and which are required. check_strategy and
# check_voice take an optional trailing brand (lane E deviation, reported): with it they return the change list.
CONTRACT = {
    "get_builder_steps": (["brand"], {"brand"}),
    "get_builder_dialogue": (["step"], {"step"}),
    "check_strategy": (["audience", "positioning", "promise", "proof", "brand"], {"audience", "positioning", "promise"}),
    "check_names": (["brand", "names"], {"brand", "names"}),
    "check_voice": (["tone", "use", "avoid", "examples", "brand"], {"tone", "use", "avoid", "examples"}),
    "suggest_palettes": (["brand", "feel", "hues", "avoid_hues", "keep_lead", "seed", "count"], {"brand"}),
    "suggest_type": (["brand", "feel", "scripts", "avoid"], {"brand"}),
    "get_logo_brief": (["brand"], {"brand"}),
    "check_logo": (["brand"], {"brand"}),
    "get_starter_patterns": (["brand"], {"brand"}),
    "get_rivals": (["brand"], {"brand"}),
    "propose_changes": (["brand", "changes", "reason", "proposed_by", "evidence"], {"brand", "changes", "reason", "proposed_by"}),
    # Phase 2 (FR-P2-14, spec Part 2 connector contract); review_design gains a trailing optional project.
    "list_projects": (["brand", "as_person"], {"brand"}),
    "get_project": (["brand", "project", "as_person"], {"brand", "project"}),
    "get_brief": (["brand", "project", "as_person"], {"brand", "project"}),
    "list_submissions": (["brand", "project", "state", "by", "as_person"], {"brand"}),
    "get_submission": (["brand", "project", "submission", "as_person"], {"brand", "project", "submission"}),
    "submit_work": (["brand", "project", "files", "pattern", "by", "values", "note", "revise"],
                    {"brand", "project", "files", "pattern", "by"}),
    "review_design": (["brand", "pattern", "colors", "pairs", "fonts", "size", "engine", "stage", "project"], {"brand"}),
}
WRITERS = {"propose_change", "propose_changes", "studio_start", "studio_claim", "studio_submit", "studio_review",
           "studio_respond", "studio_resolve", "studio_propose", "submit_work"}
EVIDENCE = "The founder's answers in the builder dialogue, 2026-12-20"


@pytest.fixture(scope="module")
def program(tmp_path_factory):
    """The program's data, builder included, as a wheel would ship it."""
    home = tmp_path_factory.mktemp("program")
    for folder in ("rules", "art", "studio", "builder"):
        shutil.copytree(PROJECT / folder, home / folder)
    shutil.copytree(PROJECT / "brands" / "sample", home / "brands" / "sample")
    return home


@pytest.fixture
def acme(program, tmp_path, monkeypatch):
    """`brandos init acme` in a temp repo, served by the adapter's store."""
    from brandos import scaffold
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    scaffold.init(root, "acme", "Acme")
    s = Store(program, company=root)
    monkeypatch.setattr(adapter, "store", s)
    monkeypatch.delenv("BRANDOS_CLI", raising=False)
    return s


def _tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and p.name != ".brandos.lock"}


def _listed_tools() -> dict:
    async def session():
        async with Client(adapter.mcp) as c:
            return {t.name: t for t in (await c.list_tools()).tools}
    return anyio.run(session)


def test_the_server_serves_42_tools_with_the_contracts_parameters():
    """Wave 2 exit: 24 + the 12 of FR-BB-14 + the 6 of FR-P2-14, named and parameterised as in the connector
    contract; only proposals, the studio's own records and submit_work are writers (BR-BB-01, FR-P2-14)."""
    tools = _listed_tools()
    assert len(tools) == 42 and set(CONTRACT) <= tools.keys()
    for name, (params, required) in CONTRACT.items():
        schema = tools[name].input_schema
        assert list(schema["properties"]) == params, name
        assert set(schema.get("required", [])) == required, name
    assert {n for n, t in tools.items() if not t.annotations.read_only_hint} == WRITERS
    assert set(tools["get_builder_dialogue"].input_schema["properties"]["step"]["enum"]) == set(STEP_ORDER)


def _brand_results(store) -> dict:
    return {
        "get_builder_steps": adapter.get_builder_steps("acme"),
        "check_strategy": adapter.check_strategy("Small cafes", "For small roasters, the scale that logs every batch.",
                                                 "Every batch logged", brand="acme"),
        "check_names": adapter.check_names("acme", ["Moorlamp"]),
        "check_voice": adapter.check_voice(["plain"], [], [], ["One.", "Two.", "Three."], brand="acme"),
        "suggest_palettes": adapter.suggest_palettes("acme", hues=["green"], seed=7, count=2),
        "suggest_type": adapter.suggest_type("acme", feel=["warm"]),
        "get_logo_brief": adapter.get_logo_brief("acme"),
        "check_logo": adapter.check_logo("acme"),
        "get_starter_patterns": adapter.get_starter_patterns("acme"),
        "get_rivals": adapter.get_rivals("acme"),
    }


def test_builder_results_about_a_brand_carry_brand_version_and_lineage(acme):
    """FR-P0-10 for every new tool about one brand, on a sub-brand too: the chain reads child first."""
    from brandos import scaffold
    version = acme.core("acme").version
    for name, out in _brand_results(acme).items():
        assert (out["brand"], out["version"], out["lineage"]) == ("acme", version, [{"id": "acme", "version": version}]), name
    scaffold.new_brand(acme, "acme-kids", "Acme Kids", "acme")
    kids = adapter.get_builder_steps("acme-kids")
    assert [r["id"] for r in kids["lineage"]] == ["acme-kids", "acme"]


def test_the_read_only_builder_tools_write_nothing(acme):
    """BR-BB-01: every builder tool except propose_changes leaves the repo's brand files byte for byte."""
    folder = acme.brands_dir / "acme"
    before = _tree(folder)
    _brand_results(acme)
    adapter.get_builder_dialogue("colors")
    adapter.check_strategy("Small cafes", "For small roasters, the scale that logs every batch.", "Every batch logged")
    assert _tree(folder) == before


def test_propose_changes_saves_one_set_and_names_the_approve_command(acme, monkeypatch):
    """FR-BB-09, FR-BB-14: the chosen palette's own changes, with evidence on the locked ones, become one open
    change set; next_step names the person's approve command. The brand itself does not change."""
    monkeypatch.setenv("BRANDOS_CLI", "/plugin/data/brandos")
    pick = adapter.suggest_palettes("acme", hues=["green"], seed=7)["palettes"][0]
    assert pick["needs_evidence"] == ["colors.lead"]  # the sample's lead is locked (OQ-BB-04, OQ-BB-09)
    changes = [{**c, "evidence": [EVIDENCE]} if c["path"] in pick["needs_evidence"] else c for c in pick["changes"]]
    core = acme.core("acme")
    out = adapter.propose_changes("acme", changes, "The palette the founder chose", "test-agent")
    assert out["kind"] == "change_set" and out["status"] == "open" and out["summary"].startswith(f"{len(changes)} changes")
    assert out["next_step"].endswith(f"/plugin/data/brandos approve acme {out['id']}")
    assert [p.id for p in acme.proposals("acme")] == [out["id"]] and acme.core("acme") == core


def test_propose_changes_refuses_and_saves_nothing(acme):
    """A pair naming an unknown colour, a locked change without its own evidence, an unknown op: each is refused
    with a readable message and proposals/ stays as it was."""
    from mcp.server.mcpserver.exceptions import ToolError
    folder = acme.brands_dir / "acme"
    before = _tree(folder)
    for changes, message in (
            ([{"op": "replace", "path": "pairs", "value": [{"foreground": "nope", "background": "paper", "use": "text"}]}], "nope"),
            ([{"op": "set", "path": "colors.lead", "value": "#2A6F4E"}], "needs evidence of its own"),
            ([{"op": "rename", "path": "colors.lead"}], "a change needs op"),
            ([], "at least one change")):
        with pytest.raises(ToolError, match=message):
            adapter.propose_changes("acme", changes, "x", "test-agent", [EVIDENCE])
    assert _tree(folder) == before


def test_check_voice_with_a_brand_follows_the_sub_brand_rule(acme):
    """Wave 1 decision D2: on a sub-brand an empty avoid list changes nothing; on the main brand it removes the item."""
    from brandos import scaffold
    scaffold.new_brand(acme, "acme-kids", "Acme Kids", "acme")
    lines = ["Weigh it once.", "Every batch, written down.", "Your scale keeps the log."]
    main = adapter.check_voice(["plain"], [], [], lines, brand="acme")
    kids = adapter.check_voice(["plain"], [], [], lines, brand="acme-kids")
    assert {"op": "remove", "path": "voice.avoid", "evidence": []} in main["changes"]
    assert not [c for c in kids["changes"] if c["op"] == "remove"]
    assert "changes" not in adapter.check_voice(["plain"], [], [], lines)


def test_check_names_flags_other_brands_but_not_this_one(acme):
    """A name equal to this brand's own id names this brand; one equal to another brand's id is refused."""
    from brandos import scaffold
    scaffold.new_brand(acme, "lumen", "Lumen")
    by = {n["name"]: n for n in adapter.check_names("acme", ["Acme", "Lumen", "Rivala"])["names"]}
    assert by["Acme"]["passed"] and not by["Lumen"]["passed"] and not by["Rivala"]["passed"]
    assert all(n["person"] == ["Trademark, domain and language checks need a person."] for n in by.values())


def test_get_builder_dialogue_gives_questions_or_says_where_the_step_lives(acme):
    from mcp.server.mcpserver.exceptions import ToolError

    from brandos.models import DIALOGUE_STEPS
    for step in DIALOGUE_STEPS:
        out = adapter.get_builder_dialogue(step)
        assert out["step"] == step and out["questions"] and out["how"]
    with pytest.raises(ToolError, match="get_art_dialogue"):
        adapter.get_builder_dialogue("art")
    with pytest.raises(ToolError, match="brandos rival add"):
        adapter.get_builder_dialogue("rivals")


def test_get_rivals_inherits_and_warns(acme):
    """FR-BB-11, FR-BB-12: a sub-brand reads its parent's rivals; the warnings name competitors with no folder."""
    from brandos import scaffold
    from brandos.models import Rival
    acme.add_rival("acme", Rival(schema_version=1, id="northlight", name="Northlight", lead_color="#1D3F8F"))
    scaffold.new_brand(acme, "acme-kids", "Acme Kids", "acme")
    out = adapter.get_rivals("acme-kids")
    assert [r["id"] for r in out["rivals"]] == ["northlight"]
    assert any("Northlight" in w for w in out["warnings"]) and any("Rival A" in w for w in out["warnings"])
    assert "never a template" in out["note"]


def test_builder_tools_over_stdio_name_their_errors(program, tmp_path):
    """The real server as an agent sees it: a refused change set is an error message, not a crash."""
    from brandos import scaffold
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    scaffold.init(root, "acme", "Acme")

    async def session():
        env = clean_env(BRANDOS_HOME=str(program), PYTHONPATH=str(PROJECT), HOME=str(tmp_path))
        params = StdioServerParameters(command=sys.executable, args=["-m", "brandos.server"], env=env, cwd=str(root))
        async with Client(params) as c:
            steps = (await c.call_tool("get_builder_steps", {"brand": "acme"})).structured_content
            assert steps["next"] == "strategy"
            bad = await c.call_tool("propose_changes", {"brand": "acme", "reason": "x", "proposed_by": "agent",
                                                        "changes": [{"op": "set", "path": "colors.lead", "value": "#2A6F4E"}]})
            assert bad.is_error and "needs evidence" in bad.content[0].text
    anyio.run(session)


def test_wheel_ships_the_builder_data(installed, tmp_path):
    """Wave 2 exit: the installed wheel (no source checkout) runs `brandos builder dialogue strategy`."""
    run = subprocess.run([installed / "bin" / "brandos", "builder", "dialogue", "strategy", "--format", "json"],
                         cwd=tmp_path, env=clean_env(HOME=str(tmp_path)), capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    assert json.loads(run.stdout)["step"] == "strategy"


def test_the_builder_skill_and_agents_section_follow_the_served_tools():
    """FR-BB-15: skills/brand-builder/SKILL.md walks the steps in STEP_ORDER, names only tools the server serves (a
    renamed tool breaks the skill here, not in an agent's hands), and both it and AGENTS.md "Building a brand" keep
    the rules: options for the person, propose_changes, and approval by a person in their terminal."""
    import re
    skill = (PROJECT / "skills" / "brand-builder" / "SKILL.md").read_text(encoding="utf-8")
    agents = (PROJECT / "AGENTS.md").read_text(encoding="utf-8")
    section = agents[agents.index("## Building a brand"):]
    section = section[: section.index("\n## ", 1)]
    tools = _listed_tools()
    named = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)(?:\(|`)", skill + section))
    fields = {"needs_evidence", "next_step", "not_started"}  # result keys and statuses, not tools
    assert len(named - fields) >= 12 and named - fields <= tools.keys(), named - fields - tools.keys()
    walk = skill[skill.index("## The steps, in order"):]
    labels = {"colors": "Colours"}
    places = [walk.index(f"**{labels.get(s, s.capitalize())}.**") for s in STEP_ORDER]
    assert places == sorted(places)
    for text in (skill, section):
        assert "propose_changes" in text and "two or three" in text.lower() and "Never decide" in text
        assert "terminal" in text and "needs_evidence" in text


def test_check_names_refuses_too_many_or_too_long_names(acme):
    """Audit finding 6: 20 000 names or a million-letter name made the tool work for seconds. At most 50 names of
    at most 200 characters, refused with a message the agent can act on."""
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="at most 50 names at a time; you gave 51"):
        adapter.check_names("acme", ["Moorlamp"] * 51)
    with pytest.raises(ToolError, match="at most 200 characters; name 2 has 201"):
        adapter.check_names("acme", ["Moorlamp", "M" * 201])
    assert len(adapter.check_names("acme", ["Moorlamp"] * 50)["names"]) == 50


# --- Phase 2 (lane E): five read tools and submit_work (FR-P2-04, FR-P2-06 to 10, FR-P2-14, BR-P2-07, OQ-P2-12) -----

PEOPLE = [{"id": "chirag", "name": "Chirag", "role": "founder"}, {"id": "maya", "name": "Maya", "role": "brand-manager"},
          {"id": "priya", "name": "Priya", "role": "designer"},
          {"id": "sam", "name": "Sam", "role": "designer", "type": "freelance", "brands": ["acme"], "projects": ["spring"]}]
ON_BRAND = {"colors": ["#1F5C4A", "#FAF6EE"], "pairs": [{"foreground": "#1C1B19", "background": "#FAF6EE", "use": "text"}],
            "fonts": ["Fraunces", "Inter"], "size": "1080x1080"}


def _review_values() -> dict:
    return {**ON_BRAND, "pairs": [adapter.PairIn(**p) for p in ON_BRAND["pairs"]]}


@pytest.fixture
def company(program, tmp_path, monkeypatch):
    """A company repo with people, starter patterns and two projects, served by the adapter's store, with the
    server's working folder at the repo root (where the plugin starts it, ADR-003)."""
    import yaml

    from brandos import scaffold
    from brandos.builder import starter
    from brandos.models import Project
    root = tmp_path / "acme-brand"
    (root / ".git").mkdir(parents=True)
    scaffold.init(root, "acme", "Acme")
    (root / "company.yaml").write_text(yaml.safe_dump({"schema_version": 1, "name": "Acme", "people": PEOPLE}),
                                       encoding="utf-8")
    s = Store(program, company=root)
    s.start_patterns("acme", starter.starter_patterns(s.core("acme")))
    for pid, team in (("spring", ["priya", "sam"]), ("secret", ["priya"])):
        s.new_project("acme", Project(schema_version=1, id=pid, name=pid.title(), goal=f"The {pid} work", lead="chirag",
                                      team=team, version=1), "chirag", "chirag", "test")
    monkeypatch.setattr(adapter, "store", s)
    for name in ("BRANDOS_CLI", "BRANDOS_AS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(root)
    return root, s


def _svg(folder: Path, name: str = "poster.svg") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect fill="#1F5C4A"/></svg>', encoding="utf-8")
    return folder / name


def _submit(root: Path, project: str = "spring", by: str = "priya", files: list[str] | None = None, **kw) -> dict:
    return adapter.submit_work("acme", project, files or [str(_svg(root / "work"))], "social-post", by,
                               adapter.ValuesIn.model_validate(ON_BRAND), **kw)


def _approve(s: Store, project: str, sid: str, reason: str) -> None:
    """As a person's terminal does it (tests only; no tool can)."""
    latest = s.revisions("acme", project, sid)[-1].id
    s.decide_submission("acme", project, sid, f"acme/{project}/{sid}/{latest}", "approve", "chirag", "chirag", reason)


def test_submit_work_stores_s1_and_names_the_persons_command(company, monkeypatch):
    """FR-P2-06, FR-P2-07, FR-P2-14: submit_work makes s1 with its stored review, in the open state, and tells the agent
    to ask a person, with the person's own command; it decides nothing."""
    root, s = company
    monkeypatch.setenv("BRANDOS_CLI", "/plugin/data/brandos")
    out = _submit(root, note="First go")
    assert (out["submission"]["id"], out["revision"]["id"], out["state"]) == ("s1", "r1", "open")
    assert out["review"]["passed_code_checks"] and out["review"]["basis"]["project_version"] == 1
    assert out["next_step"].startswith("Ask a person") and "/plugin/data/brandos submission approve|request-changes|reject " \
        "acme/spring/s1 --as" in out["next_step"]
    assert s.submission_decisions("acme", "spring", "s1") == [] and s.memory("acme") == []
    assert (root / "brands/acme/projects/spring/submissions/s1/r1/poster.svg").is_file()


def test_submit_work_revises_only_with_the_submissions_pattern(company):
    """FR-P2-08: revise=s1 adds r2 after a person asked for changes; another pattern is refused, nothing written."""
    from mcp.server.mcpserver.exceptions import ToolError
    root, s = company
    _submit(root)
    s.decide_submission("acme", "spring", "s1", "acme/spring/s1/r1", "request-changes", "chirag", "chirag", "Bigger")
    before = _tree(root / "brands")
    with pytest.raises(ToolError, match="follows pattern 'social-post'"):
        adapter.submit_work("acme", "spring", [str(_svg(root / "v2"))], "website-hero", "priya", revise="s1")
    assert _tree(root / "brands") == before
    out = _submit(root, files=[str(_svg(root / "v2"))], revise="s1")
    assert (out["revision"]["id"], out["state"]) == ("r2", "open")


def _outside_cases(root: Path, outside: Path, monkeypatch) -> dict:
    """Each way a file outside the working folder (or a file the store must refuse) could be handed to submit_work."""
    import os
    real = _svg(outside)
    (root / "linked-out").symlink_to(outside)
    _svg(root / "inside")
    (root / "linked-in").symlink_to(root / "inside")
    os.link(real, root / "hard.svg")
    os.mkfifo(root / "pipe.svg")
    return {"outside by path": (str(real), "outside the working folder"),
            "outside through ..": ("work/../../outside/poster.svg", "outside the working folder"),
            "a linked folder pointing out": ("linked-out/poster.svg", "outside the working folder"),
            "a linked folder pointing in": ("linked-in/poster.svg", "link"),
            "a hard link to an outside file": ("hard.svg", "link"),
            "a FIFO": ("pipe.svg", "not a regular file")}


@pytest.mark.parametrize("case", ["outside by path", "outside through ..", "a linked folder pointing out",
                                  "a linked folder pointing in", "a hard link to an outside file", "a FIFO",
                                  "a file swapped during the copy"])
def test_submit_work_refuses_files_from_outside_the_working_folder(company, tmp_path, monkeypatch, case):
    """OQ-P2-12: submit_work copies only files whose realpath is inside the server's working folder; inside it the
    store still refuses a link at any level, a hard link, a FIFO and a file swapped while it is copied (ADR-016).
    Each refusal is an error the agent reads, and brands/ and the staging folder are left as they were."""
    import os

    from mcp.server.mcpserver.exceptions import ToolError
    root, s = company
    cases = _outside_cases(root, tmp_path / "outside", monkeypatch)
    if case == "a file swapped during the copy":
        target, other = _svg(root / "work"), _svg(tmp_path / "other", "x.svg")
        real_open, done = os.open, []

        def swapping(path, flags, *a, **k):
            if not done and Path(path) == target:
                done.append(True)
                os.replace(other, target)
            return real_open(path, flags, *a, **k)

        monkeypatch.setattr(os, "open", swapping)
        name, match = str(target), "changed while"
    else:
        name, match = cases[case]
    before = _tree(root / "brands")
    with pytest.raises(ToolError, match=match):
        adapter.submit_work("acme", "spring", [name], "social-post", "priya")
    assert _tree(root / "brands") == before
    assert not (root / ".brandos-tmp").exists() or not any((root / ".brandos-tmp").iterdir())


def test_the_project_tools_carry_brand_version_and_lineage(company):
    """FR-P0-10 for every Phase 2 result about one brand."""
    root, s = company
    made = _submit(root)
    version = s.core("acme").version
    results = {"list_projects": adapter.list_projects("acme"), "get_project": adapter.get_project("acme", "spring"),
               "get_brief": adapter.get_brief("acme", "spring"), "list_submissions": adapter.list_submissions("acme"),
               "get_submission": adapter.get_submission("acme", "spring", "s1"), "submit_work": made}
    for name, out in results.items():
        assert (out["brand"], out["version"], out["lineage"]) == ("acme", version, [{"id": "acme", "version": version}]), name


def test_the_read_tools_write_nothing(company):
    root, s = company
    _submit(root)
    before = _tree(root)
    adapter.list_projects("acme"), adapter.get_project("acme", "spring"), adapter.get_brief("acme", "spring")
    adapter.list_submissions("acme", "spring", "open", "priya"), adapter.get_submission("acme", "spring", "s1")
    assert _tree(root) == before


def test_the_read_tools_show_what_they_hold(company):
    """FR-P2-01 to 04, FR-P2-10: the project with its patterns' sources, its submissions with their state, the
    submission with every revision and decision, and the brief with the project's approved work."""
    root, s = company
    _submit(root)
    _approve(s, "spring", "s1", "The reference look")
    project = adapter.get_project("acme", "spring")
    assert project["project"]["goal"] == "The spring work" and project["history"][0]["action"] == "created"
    assert {p["source"] for p in project["patterns"]} == {"brand"} and project["submissions"][0]["state"] == "approved"
    sub = adapter.get_submission("acme", "spring", "s1")
    assert sub["state"] == "approved" and [d["reason"] for d in sub["decisions"]] == ["The reference look"]
    assert Path(sub["revisions"][0]["paths"]["poster.svg"]).is_file() and "nothing more" in sub["next_step"]
    assert "The reference look" in adapter.get_brief("acme", "spring")["brief"]
    assert [x["state"] for x in adapter.list_submissions("acme", state="approved")["submissions"]] == ["approved"]
    assert adapter.list_submissions("acme", state="open")["submissions"] == []
    assert adapter.list_submissions("acme", by="maya")["submissions"] == []


def test_list_submissions_refuses_an_unknown_state(company):
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="unknown state 'done'"):
        adapter.list_submissions("acme", state="done")


@pytest.mark.parametrize("how", ["as_person", "BRANDOS_AS"])
def test_a_freelancer_sees_only_their_projects_through_every_read_tool(company, monkeypatch, how):
    """BR-P2-07: as sam (freelance, spring only) the secret project is not listed, cannot be read, and its approved
    work is not a reference in review_design; a hidden project answers as a missing one would."""
    from mcp.server.mcpserver.exceptions import ToolError
    root, s = company
    _submit(root, project="secret")
    _approve(s, "secret", "s1", "Secret look")
    _submit(root, files=[str(_svg(root / "a"))])
    _approve(s, "spring", "s1", "Spring look")
    seen = "sam" if how == "as_person" else None
    if how == "BRANDOS_AS":
        monkeypatch.setenv("BRANDOS_AS", "sam")
    assert [p["id"] for p in adapter.list_projects("acme", seen)["projects"]] == ["spring"]
    assert {x["project"] for x in adapter.list_submissions("acme", as_person=seen)["submissions"]} == {"spring"}
    for call in (lambda: adapter.get_project("acme", "secret", seen), lambda: adapter.get_brief("acme", "secret", seen),
                 lambda: adapter.get_submission("acme", "secret", "s1", seen),
                 lambda: adapter.list_submissions("acme", "secret", as_person=seen),
                 lambda: adapter.get_project("acme", "nowhere", seen)):
        with pytest.raises(ToolError, match="may not see a project"):
            call()
    if how == "BRANDOS_AS":
        refs = adapter.review_design("acme", "social-post", **_review_values(), project="spring")["references"]
        assert [r["project"] for r in refs] == ["spring"]
        monkeypatch.delenv("BRANDOS_AS")
    refs = adapter.review_design("acme", "social-post", **_review_values(), project="spring")["references"]
    assert [r["project"] for r in refs] == ["spring", "secret"]   # nobody named: every project


def _clone_merged(root: Path, project: str, sid: str) -> None:
    """A second memory entry for one submission, as a git merge of two clones leaves it (ADR-015). Test files only."""
    import yaml
    index = root / "brands/acme/memory/index.yaml"
    data = yaml.safe_load(index.read_text(encoding="utf-8"))
    data["entries"].append(next(e for e in data["entries"] if (e["project"], e["submission"]) == (project, sid)))
    index.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


@pytest.mark.parametrize("how", ["as_person", "BRANDOS_AS"])
def test_a_stored_review_shows_a_freelancer_only_their_projects_references(company, monkeypatch, how):
    """BR-P2-07, the audit's leak_mcp.py: priya (sees every project) submits spring work whose stored review lists
    secret's approved work, its reason and a withheld secret submission. As sam, get_submission and a submit_work
    made by priya leave all three out, so the hidden project looks as if it did not exist; named nobody, they show."""
    root, s = company
    _submit(root, project="secret")
    _approve(s, "secret", "s1", "SECRET-APPROVAL-REASON")
    _submit(root, project="secret", files=[str(_svg(root / "b"))])
    _approve(s, "secret", "s2", "Doubled secret look")
    _clone_merged(root, "secret", "s2")
    _submit(root, files=[str(_svg(root / "a"))])
    stored = s.revisions("acme", "spring", "s1")[-1].review
    assert [r.reason for r in stored.references] == ["SECRET-APPROVAL-REASON"] and stored.references_withheld
    seen = "sam" if how == "as_person" else None
    if how == "BRANDOS_AS":
        monkeypatch.setenv("BRANDOS_AS", "sam")
    view = adapter.get_submission("acme", "spring", "s1", seen)
    assert "secret" not in json.dumps(view).lower() and "SECRET-APPROVAL" not in json.dumps(view)
    review = view["revisions"][0]["review"]
    assert (review["references"], review["discouraged"], review["references_withheld"]) == ([], [], [])
    if how == "BRANDOS_AS":   # submit_work has no as_person; BRANDOS_AS names the reader of its result
        made = _submit(root, files=[str(_svg(root / "c"))])
        assert "secret" not in json.dumps(made).lower()
        monkeypatch.delenv("BRANDOS_AS")
    review = adapter.get_submission("acme", "spring", "s1")["revisions"][0]["review"]
    assert [r["reason"] for r in review["references"]] == ["SECRET-APPROVAL-REASON"]
    assert review["references_withheld"][0].startswith("secret/s2 withheld")


def test_an_unknown_as_person_lists_nobody(company):
    """A name that is not a person is refused without listing the people in company.yaml."""
    from mcp.server.mcpserver.exceptions import ToolError
    for call in (lambda: adapter.list_projects("acme", "nobody"), lambda: adapter.get_submission("acme", "spring", "s1", "nobody"),
                 lambda: adapter.list_submissions("acme", as_person="nobody")):
        with pytest.raises(ToolError, match="'nobody' is not a person in company.yaml") as e:
            call()
        assert not any(p["id"] in str(e.value).replace("'nobody'", "") for p in PEOPLE)


def test_submit_work_refuses_a_file_from_the_brands_folder(company):
    """The audit's copyhidden.py: a stored file of a hidden project (inside the working folder, so files_inside lets
    it through) cannot be submitted into a visible project; nothing is written."""
    from mcp.server.mcpserver.exceptions import ToolError
    root, s = company
    _submit(root, project="secret")
    stored = "brands/acme/projects/secret/submissions/s1/r1/poster.svg"
    assert (root / stored).is_file()
    before = _tree(root / "brands")
    with pytest.raises(ToolError, match="inside the brands folder"):
        adapter.submit_work("acme", "spring", [stored], "social-post", "sam")
    assert _tree(root / "brands") == before


def test_review_design_without_a_project_is_unchanged(company):
    """review_design's new trailing project is optional: without it the result has no project keys."""
    out = adapter.review_design("acme", "social-post", **_review_values())
    assert "project" not in out and "references" not in out and "basis" not in out


def test_the_projects_skill_and_agents_section_follow_the_served_tools():
    """skills/projects/SKILL.md and AGENTS.md "Projects and submissions" name only tools the server serves (a renamed
    tool breaks them here, not in an agent's hands), use the six project tools, and keep the rule: a person decides,
    in their terminal, by typing the path; the agent never runs a person command."""
    import re
    skill = (PROJECT / "skills" / "projects" / "SKILL.md").read_text(encoding="utf-8")
    agents = (PROJECT / "AGENTS.md").read_text(encoding="utf-8")
    section = agents[agents.index("## Projects and submissions"):]
    section = section[: section.index("\n## ", 1)]
    tools = _listed_tools()
    fields = {"next_step", "as_person", "judge_now", "for_people"}  # result keys and parameters, not tools
    named = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)(?:\(|`)", skill + section)) - fields
    assert {"list_projects", "get_project", "get_brief", "get_submission", "submit_work", "review_design"} <= named
    assert named <= tools.keys(), named - tools.keys()
    for text in (skill, section):
        assert "terminal" in text and "Never run" in text and "submit_work" in text and "no score" in text.lower()
