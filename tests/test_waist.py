"""Wave 1 narrow waist: the shared shapes and seams every lane builds on (ADR-001 to ADR-006).

Integrator-owned. A lane that needs one of these to change files a CR; it never edits this file.
"""
import ast
import hashlib
import inspect
import tomllib
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from brandos import checks, config, inherit, layout
from brandos.models import (
    MAX_EXTENDS_DEPTH,
    STATUS_ORDER,
    BrandRef,
    Company,
    Config,
    Core,
    SubBrand,
)
from brandos.store import BrandError, Store, _dump

PROJECT = Path(__file__).resolve().parent.parent
SAMPLE = PROJECT / "brands" / "sample" / "core.yaml"


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in ("BRANDOS_HOME", "BRANDOS_BRANDS", "BRANDOS_PROJECT", "BRANDOS_CLI", "BRANDOS_CONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


# --- brandos.toml (FR-P0-03) -----------------------------------------------------------------------------

def test_config_defaults_are_todays_check_values():
    """BR-P0-03: no brandos.toml means the exact thresholds checks.py uses today."""
    t = Config().thresholds
    assert t.contrast.model_dump() == checks.MIN_CONTRAST
    assert t.cvd_distance == checks.MIN_CVD_DISTANCE
    assert t.rival_distance == checks.MIN_COMPETITOR_DISTANCE
    assert Config().rules.off == [] and Config().rules.folders == [] and Config().reviewer.ai == "none"


def test_config_reads_a_toml_file():
    text = """
schema_version = 1
[rules]
off = ["open-color-space"]
folders = ["rules"]
[thresholds]
cvd_distance = 9
[thresholds.contrast]
text = 7.0
[reviewer]
ai = "none"
"""
    c = Config.model_validate(tomllib.loads(text))
    assert c.rules.off == ["open-color-space"] and c.thresholds.contrast.text == 7.0 and c.thresholds.cvd_distance == 9


@pytest.mark.parametrize("bad", [
    {"colour": {}},                                    # unknown table
    {"rules": {"disabled": ["x"]}},                    # unknown key
    {"thresholds": {"contrast": {"body": 4.5}}},       # unknown use
    {"thresholds": {"contrast": {"text": 0.5}}},       # below 1:1
    {"reviewer": {"ai": "claude"}},                    # only none in this wave
    {"schema_version": 2},                             # a future format
])
def test_config_rejects_unknown_or_bad_keys(bad):
    with pytest.raises(ValidationError):
        Config.model_validate(bad)


# --- company.yaml (FR-P0-05) -----------------------------------------------------------------------------

def company(**person):
    return {"schema_version": 1, "name": "Acme", "people": [{"id": "chirag", "name": "Chirag", "role": "founder", **person}]}


def test_company_reads_people_and_roles():
    c = Company.model_validate(company(type="in-house", brands=["acme"], projects=["spring"]))
    assert c.people[0].role == "founder" and c.people[0].brands == ["acme"]


def test_company_rejects_unknown_role_naming_the_allowed_ones():
    with pytest.raises(ValidationError) as e:
        Company.model_validate(company(role="boss"))
    for role in ("founder", "creative-director", "brand-manager", "designer", "agency", "ai-agent"):
        assert role in str(e.value)


@pytest.mark.parametrize("bad", [
    {"type": "contractor"},
    {"id": "Not A Slug"},
    {"email": "x@example.com"},
])
def test_company_rejects_bad_people(bad):
    with pytest.raises(ValidationError):
        Company.model_validate(company(**bad))


def test_company_rejects_duplicate_ids():
    data = company()
    data["people"].append({"id": "chirag", "name": "Other", "role": "designer"})
    with pytest.raises(ValidationError, match="twice"):
        Company.model_validate(data)


# --- core.yaml and sub-brands (FR-P0-08, FR-P0-14) --------------------------------------------------------

# sha256 of store._dump(Core.model_validate(tests/core.yaml).model_dump()) computed by main at 30234cc, before Wave 1.
MAIN_DUMP_SHA256 = "f9663c057f102c7e824ad0343f3d00211bfba0a219813d0ee87d2fa325a50184"


def test_existing_core_files_load_and_dump_unchanged():
    """BR-P0-03: an existing core.yaml loads and dumps byte for byte as main wrote it."""
    data = yaml.safe_load((PROJECT / "tests" / "core.yaml").read_text(encoding="utf-8"))
    core = Core.model_validate(data)
    assert core.schema_version == 1 and core.extends is None
    assert hashlib.sha256(_dump(core.model_dump()).encode("utf-8")).hexdigest() == MAIN_DUMP_SHA256
    resolved = core.model_copy(update={"extends": "parent"})  # how the resolver marks a resolved view (ADR-004)
    assert resolved.extends == "parent"
    assert hashlib.sha256(_dump(resolved.model_dump()).encode("utf-8")).hexdigest() == MAIN_DUMP_SHA256


def test_core_refuses_extends_on_input():
    data = yaml.safe_load((PROJECT / "tests" / "core.yaml").read_text(encoding="utf-8"))
    with pytest.raises(ValidationError, match="sub-brand"):
        Core.model_validate({**data, "extends": "acme"})


def test_store_resolves_a_sub_brand_and_leaves_its_file_partial(tmp_path):
    """FR-P0-08, ADR-004: a core.yaml with extends reads as its parent overlaid with itself, as a Core that names
    its parent; own() gives the stored SubBrand; the file on disk is untouched. An unknown parent is named.
    Replaces test_store_refuses_a_sub_brand_until_resolution_lands (CR-4)."""
    brands = tmp_path / "brands"
    (brands / "sample").mkdir(parents=True)
    (brands / "sample" / "core.yaml").write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    (brands / "kids").mkdir()
    text = yaml.safe_dump({"schema_version": 1, "id": "kids", "name": "Kids", "version": "0.1", "extends": "sample"})
    (brands / "kids" / "core.yaml").write_text(text, encoding="utf-8")
    store = Store(brands=brands)
    parent, kids = store.core("sample"), store.core("kids")
    assert isinstance(kids, Core) and kids.extends == "sample" and (kids.id, kids.name, kids.version) == ("kids", "Kids", "0.1")
    assert kids.colors == parent.colors and kids.strategy == parent.strategy and kids.pairs == parent.pairs
    assert isinstance(store.own("kids"), SubBrand) and store.own("kids").colors == {}
    assert store.lineage("kids") == [BrandRef(id="kids", version="0.1"), BrandRef(id="sample", version=parent.version)]
    assert (brands / "kids" / "core.yaml").read_text(encoding="utf-8") == text
    (brands / "orphan").mkdir()
    (brands / "orphan" / "core.yaml").write_text(yaml.safe_dump(
        {"schema_version": 1, "id": "orphan", "name": "Orphan", "version": "0.1", "extends": "nobody"}), encoding="utf-8")
    with pytest.raises(BrandError, match="'orphan' extends 'nobody'"):
        store.core("orphan")


def test_sub_brand_file_holds_only_what_differs():
    sub = SubBrand.model_validate({"schema_version": 1, "id": "acme-kids", "name": "Acme Kids", "version": "0.1",
                                   "extends": "acme"})
    assert sub.colors == {} and sub.pairs is None and sub.competitors is None
    assert sub.model_dump(exclude_defaults=True) == {"schema_version": 1, "id": "acme-kids", "name": "Acme Kids",
                                                     "version": "0.1", "extends": "acme"}


@pytest.mark.parametrize("bad", [
    {"extends": "acme-kids"},          # itself
    {"extends": "Acme"},               # not a slug
    {"logo": {}},                      # unknown section
    {"schema_version": 2},             # a future format
])
def test_sub_brand_rejects(bad):
    data = {"schema_version": 1, "id": "acme-kids", "name": "Acme Kids", "version": "0.1", "extends": "acme", **bad}
    with pytest.raises(ValidationError):
        SubBrand.model_validate(data)


def test_inheritance_constants():
    assert STATUS_ORDER == ("experimental", "flexible", "locked")
    assert MAX_EXTENDS_DEPTH == 3


# --- seams: the signatures lanes implement and call (ADR-001 to ADR-006) ----------------------------------

SEAMS = {
    layout.find_company_root: ["start"],
    layout.company_root_beside: ["brands"],
    inherit.parent_chain: ["brand", "extends_of"],
    inherit.overlay: ["parent", "child"],
    config.load_config: ["root"],
    config.company_rule_files: ["root", "config"],
    config.check_rule_ids: ["config", "known"],
    config.active_rules: ["rules", "config"],
    config.active_findings: ["findings", "config"],
    config.load_company: ["root", "brand_ids"],
    Store.__init__: ["self", "root", "brands", "company"],
    Store.core: ["self", "brand"],
    Store.own: ["self", "brand"],
    Store.lineage: ["self", "brand"],
    Store.projects: ["self", "brand"],
    Store.migrate: ["self", "brand"],
    Store.new: ["self", "brand", "name", "extends"],
    Store.new_company: ["self", "root", "company"],
    Store.company: ["self"],
    checks.check_core: ["core", "config"],
    checks.check_design: ["core", "retired", "colors", "pairs", "fonts", "config"],
    checks.check_pattern: ["core", "pattern", "colors", "pairs", "fonts", "size", "config"],
}


@pytest.mark.parametrize("fn", list(SEAMS), ids=lambda f: f.__qualname__)
def test_seam_signatures(fn):
    assert list(inspect.signature(fn).parameters) == SEAMS[fn]


def test_store_without_a_company_behaves_as_today(tmp_path):
    """BR-P0-03: outside a company repo the store has no company, default settings and today's brands folder."""
    store = Store(brands=tmp_path / "brands")
    assert store.config == Config() and store.company() is None
    assert store.company_root is None  # the test runs in an empty temp folder


def test_explicit_company_root_holds_the_brands(tmp_path):
    store = Store(company=tmp_path)
    assert store.company_root == tmp_path and store.brands_dir == tmp_path / "brands"


def test_main_brand_lineage_is_itself():
    store = Store(brands=PROJECT / "brands")
    assert store.lineage("sample") == [BrandRef(id="sample", version=store.core("sample").version)]


def test_brand_error_is_shared():
    from brandos.errors import BrandError as shared
    assert BrandError is shared


# --- negative space: nothing outside a person's terminal approves (BR-P0-01) ------------------------------

# _approve: the private body of approve, reachable by name (audit HIGH, fixed under CR-7 Amendment 1).
DECIDING = {"approve", "reject", "rollback", "decide", "_approve"}
# Where a deciding operation may be named: the store and studio engine define them, the CLI asks a person.
MAY_CALL_DECIDING = {"brandos/store.py", "brandos/studio/engine.py", "brandos/cli.py"}
ADAPTERS = ["brandos/server.py", "brandos/service.py", "brandos/adapters/*.py"]


def _py(path: Path):
    return ast.parse(path.read_text(encoding="utf-8"), str(path))


def _modules():
    return [(p.relative_to(PROJECT).as_posix(), _py(p)) for p in sorted((PROJECT / "brandos").rglob("*.py"))
            if "__pycache__" not in p.parts]


def _deciding_names(node) -> list[tuple[int, str]]:
    """Every way a node names a deciding operation: x.approve (called or not, so f = store.approve counts),
    getattr(x, "approve"), and from-imports of the name."""
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Attribute) and n.attr in DECIDING:
            out.append((n.lineno, n.attr))
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "getattr" and len(n.args) > 1
              and isinstance(n.args[1], ast.Constant) and n.args[1].value in DECIDING):
            out.append((n.lineno, f"getattr {n.args[1].value}"))
        elif isinstance(n, ast.ImportFrom):
            out += [(n.lineno, f"import {a.name}") for a in n.names if a.name in DECIDING]
    return out


def test_only_the_terminal_names_deciding_operations():
    """Generated complement of the allow-table: every other module never names approve/reject/rollback/decide."""
    offenders = [f"{rel}:{line} {what}" for rel, tree in _modules() if rel not in MAY_CALL_DECIDING
                 for line, what in _deciding_names(tree)]
    assert offenders == []


def _tools() -> list[tuple[str, ast.FunctionDef]]:
    out = []
    for path in sorted(p for pattern in ("server.py", "adapters/*.py") for p in (PROJECT / "brandos").glob(pattern)):
        for node in ast.walk(_py(path)):
            if isinstance(node, ast.FunctionDef) and any(
                    isinstance(d, ast.Call) and getattr(d.func, "id", None) == "tool" for d in node.decorator_list):
                out.append((path.relative_to(PROJECT).as_posix(), node))
    return out


def _imports(rel: str, tree: ast.AST) -> set[str]:
    """brandos/ files this module imports, absolute or relative."""
    pkg = list(Path(rel).with_suffix("").parts[:-1])
    out = set()
    for n in ast.walk(tree):
        targets = []
        if isinstance(n, ast.Import):
            targets = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = ".".join([*(pkg[: len(pkg) - (n.level - 1)] if n.level else []), *([n.module] if n.module else [])])
            targets = [base, *(f"{base}.{a.name}" for a in n.names)]
        for t in targets:
            for cand in (PROJECT / Path(*t.split("."))).with_suffix(".py"), PROJECT / Path(*t.split(".")) / "__init__.py":
                if t.startswith("brandos") and cand.is_file():
                    out.add(cand.relative_to(PROJECT).as_posix())
    return out


def _reachable_deciding(start: str, fn: ast.FunctionDef, defs, reach) -> list[str]:
    """Over-approximate call graph: follow every called name to every function or method of that name in the
    modules the caller imports (transitively). The store's internals are not followed: reaching its deciding
    methods by name is what counts."""
    seen, todo, hits = set(), [(start, fn)], []
    while todo:
        where, node = todo.pop()
        for line, what in _deciding_names(node):
            hits.append(f"{where}:{line} {what}")
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", None)
                for rel, target in defs.get(name, []):
                    if rel in reach[start] and rel != "brandos/store.py" and (rel, name) not in seen:
                        seen.add((rel, name))
                        todo.append((rel, target))
    return hits


def test_no_mcp_tool_reaches_a_deciding_operation():
    """BR-P0-01: no MCP tool body reaches approve, reject, rollback or decide, directly or through service.py,
    review.py or the studio."""
    modules = dict(_modules())
    direct = {rel: _imports(rel, tree) | {rel} for rel, tree in modules.items()}
    reach = {}
    for rel in direct:
        seen, todo = set(), [rel]
        while todo:
            r = todo.pop()
            if r not in seen:
                seen.add(r)
                todo += direct.get(r, set())
        reach[rel] = seen
    defs: dict[str, list[tuple[str, ast.AST]]] = {}
    for rel, tree in modules.items():
        for n in ast.walk(tree):
            if isinstance(n, ast.FunctionDef) and n.name not in DECIDING:
                defs.setdefault(n.name, []).append((rel, n))
    tools = _tools()
    assert len(tools) >= 24
    assert not [t for _, t in tools if set(t.name.split("_")) & DECIDING]
    assert "brandos/cli.py" not in reach["brandos/server.py"]
    reached = {f"{rel}:{t.name}": hits for rel, t in tools if (hits := _reachable_deciding(rel, t, defs, reach))}
    assert reached == {}


# --- BR-P0-02: every check call passes the company config (ADR-005) ---------------------------------------

CHECKS = {"check_core": 1, "check_design": 5, "check_pattern": 6}  # positional index of `config`
CONFIG_OFFENDERS: dict[str, str] = {}  # known before Wave 1; exit criteria (cli.py: lane D, done)


def _check_calls(rel: str, tree: ast.AST) -> list[str]:
    names = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and (n.module or "").endswith("checks"):
            names.update({a.asname or a.name: a.name for a in n.names if a.name in CHECKS})
    missing = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        local = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", None)
        real = names.get(local, local if isinstance(n.func, ast.Attribute) else None)
        if real not in CHECKS:
            continue
        passes = any(k.arg == "config" or k.arg is None for k in n.keywords) or len(n.args) > CHECKS[real] or any(
            isinstance(a, ast.Starred) for a in n.args)
        if not passes:
            missing.append(f"{rel}:{n.lineno} {local}")
    return missing


def _check_callers():
    return [rel for rel, tree in _modules() if rel != "brandos/checks.py" and _check_calls(rel, tree)
            or rel in CONFIG_OFFENDERS or rel in ("brandos/store.py", "brandos/review.py")]


@pytest.mark.parametrize("rel", [
    pytest.param(rel, marks=pytest.mark.xfail(reason=f"{CONFIG_OFFENDERS[rel]} passes store.config", strict=False))
    if rel in CONFIG_OFFENDERS else rel for rel in sorted(set(_check_callers()))])
def test_every_check_call_passes_config(rel):
    tree = _py(PROJECT / rel)
    assert _check_calls(rel, tree) == []
