"""The company repo layout and how its root is found (FR-P0-06, FR-P0-07, ADR-003). No file is written here.

Owned by lane C. store.py calls find_company_root() from brands_dir() and Store.company_root.
"""
from pathlib import Path

CONFIG_FILE = "brandos.toml"   # marks the company root (FR-P0-03)
COMPANY_FILE = "company.yaml"  # people and roles (FR-P0-05)
BRANDS = "brands"              # <root>/brands/<brand-id>/core.yaml
RULES = "rules"                # the default company rule folder created by brandos init (FR-P0-11)
PROJECTS = "projects"          # <brand folder>/projects/<project-id>/ (FR-P0-07)
CONFIG_ENV = "BRANDOS_CONFIG"  # path to a brandos.toml; its folder is the company root


def find_company_root(start: Path | None = None) -> Path | None:
    """The company repo root, or None when there is none (FR-P0-06). Used only when no brands folder was named.

    Order: BRANDOS_CONFIG (the folder of that brandos.toml; a missing file is a BrandError), else the nearest folder
    from `start` (default: the current folder) upward that holds brandos.toml. The walk stops at the git root that
    contains `start` and never looks above $HOME; with no git root above `start`, only `start` itself is checked.
    None means today's lookup applies unchanged (BR-P0-03). // OQ-P0-02 assumption

    STUB (lane C): always None until implemented.
    """
    return None


def company_root_beside(brands: Path) -> Path | None:
    """The company root when the brands folder was named (Store(brands=...) or BRANDOS_BRANDS) (FR-P0-06).

    Company settings come from the same place as the brands: BRANDOS_CONFIG's folder when set, else brands.parent
    when it holds brandos.toml, else None. Never discovers from the current folder. // OQ-P0-02 assumption

    STUB (lane C): always None until implemented.
    """
    return None
