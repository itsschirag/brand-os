"""Wave 1 narrow waist: the shared shapes and seams every lane builds on (ADR-001 to ADR-006).

Integrator-owned. A lane that needs one of these to change files a CR; it never edits this file.
"""
import ast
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
from brandos.store import BrandError, Store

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

def test_existing_core_files_load_and_dump_unchanged():
    data = yaml.safe_load(SAMPLE.read_text(encoding="utf-8"))
    core = Core.model_validate(data)
    assert core.schema_version == 1 and core.extends is None
    assert "extends" not in core.model_dump()
    resolved = core.model_copy(update={"extends": "parent"})
    assert "extends" not in resolved.model_dump()  # a resolved view can never write extends, or a parent's values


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

DECIDING = {"approve", "reject", "rollback", "decide"}
# Where a deciding call may appear: the store and studio engine define them, the CLI asks a person at a terminal.
MAY_CALL_DECIDING = {"brandos/store.py", "brandos/studio/engine.py", "brandos/cli.py"}


def _py(path: Path):
    return ast.parse(path.read_text(encoding="utf-8"), str(path))


def test_no_mcp_tool_can_decide():
    adapters = [PROJECT / "brandos" / "server.py", *sorted((PROJECT / "brandos" / "adapters").glob("*.py"))]
    tools = []
    for path in adapters:
        for node in ast.walk(_py(path)):
            if isinstance(node, ast.FunctionDef) and any(
                    isinstance(d, ast.Call) and getattr(d.func, "id", None) == "tool" for d in node.decorator_list):
                tools.append(node.name)
    assert len(tools) >= 24
    assert not [t for t in tools if set(t.split("_")) & DECIDING]


def test_only_the_terminal_calls_deciding_operations():
    """Generated complement of the allow-table: every other module makes no approve/reject/rollback/decide call."""
    offenders = []
    for path in sorted((PROJECT / "brandos").rglob("*.py")):
        rel = path.relative_to(PROJECT).as_posix()
        if rel in MAY_CALL_DECIDING:
            continue
        for node in ast.walk(_py(path)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in DECIDING:
                offenders.append(f"{rel}:{node.lineno} calls {node.func.attr}")
    assert offenders == []

