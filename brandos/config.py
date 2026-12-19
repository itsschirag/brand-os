"""Company settings: brandos.toml, company rule folders and company.yaml (FR-P0-03, FR-P0-04, FR-P0-05, ADR-005).

Owned by lane B. Reads only: company.yaml is written by store.py (BR-P0-04). This module must not import store.py
at module level (store.py imports it); import inside a function if a store helper such as _read is needed.
"""
from collections.abc import Iterable
from pathlib import Path

from .models import Company, Config, Finding, Rule


def load_config(root: Path | None) -> Config:
    """brandos.toml at the company root as a Config (FR-P0-03). No root or no file: Config(), today's defaults.

    Unknown keys or bad values are a BrandError naming the file and the key.

    STUB (lane B): always Config().
    """
    return Config()


def company_rule_files(root: Path | None, config: Config) -> list[Path]:
    """Rule files (*.yaml) in the company's rule folders, resolved against the root, sorted (FR-P0-04).

    A folder outside the root or missing is a BrandError. They load beside the built-in rules with the same schema;
    Store._load_rules already refuses an id used twice, which covers a clash with a built-in rule.

    STUB (lane B): always [].
    """
    return []


def check_rule_ids(config: Config, known: set[str]) -> None:
    """BrandError naming every id in config.rules.off that is not a loaded rule (FR-P0-03).

    STUB (lane B): accepts anything.
    """


def active_rules(rules: list[Rule], config: Config) -> list[Rule]:
    """The rules that are switched on (FR-P0-03).

    STUB (lane B): returns rules unchanged.
    """
    return rules


def active_findings(findings: list[Finding], config: Config) -> list[Finding]:
    """Findings without those citing a rule that is switched off, so no output cites an off rule (FR-P0-03).

    STUB (lane B): returns findings unchanged.
    """
    return findings


def load_company(root: Path | None, brand_ids: Iterable[str]) -> Company | None:
    """company.yaml at the company root, validated (FR-P0-05). None when there is no root or no file.

    A BrandError names unknown roles (with the allowed list), duplicate ids, and brand ids not in `brand_ids`.

    STUB (lane B): always None.
    """
    return None
