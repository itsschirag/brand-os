"""The company repo layout and how its root is found (FR-P0-06, FR-P0-07, ADR-003). No file is written here.

Owned by lane C. store.py calls find_company_root() from brands_dir() and Store.company_root.
"""
import os
from pathlib import Path

from .errors import BrandError

CONFIG_FILE = "brandos.toml"   # marks the company root (FR-P0-03)
COMPANY_FILE = "company.yaml"  # people and roles (FR-P0-05)
BRANDS = "brands"              # <root>/brands/<brand-id>/core.yaml
RULES = "rules"                # the default company rule folder created by brandos init (FR-P0-11)
PROJECTS = "projects"          # <brand folder>/projects/<project-id>/ (FR-P0-07)
CONFIG_ENV = "BRANDOS_CONFIG"  # path to a brandos.toml; its folder is the company root


def _config_root(value: str) -> Path:
    """The folder of the brandos.toml named by BRANDOS_CONFIG. A wrong name or a missing file is an error, so a
    typo never silently falls back to another company's settings."""
    path = Path(value).expanduser().resolve()
    if path.name != CONFIG_FILE:
        raise BrandError(f"{CONFIG_ENV} must be the path of a {CONFIG_FILE} file, not {path}")
    if not path.is_file():
        raise BrandError(f"{CONFIG_ENV} names {path}, which does not exist")
    return path.parent


def _home() -> Path | None:
    try:
        return Path.home().resolve()
    except (RuntimeError, KeyError):  # no HOME and no password entry: no bound to apply
        return None


def _walk(start: Path) -> list[Path]:
    """The folders the upward walk may check for brandos.toml, nearest first: up to the git root that holds `start`,
    only `start` itself when there is no git root, and never a folder above $HOME. // OQ-P0-02 assumption"""
    folders = [start, *start.parents]
    git = next((i for i, folder in enumerate(folders) if (folder / ".git").exists()), None)  # a file in a worktree
    folders = folders[: git + 1] if git is not None else folders[:1]
    home = _home()
    if home is None:
        return folders
    if home in folders:
        return folders[: folders.index(home) + 1]
    return [folder for folder in folders if folder not in home.parents]


def find_company_root(start: Path | None = None) -> Path | None:
    """The company repo root, or None when there is none (FR-P0-06). Used only when no brands folder was named.

    Order: BRANDOS_CONFIG (the folder of that brandos.toml; a missing file is a BrandError), else the nearest folder
    from `start` (default: the current folder) upward that holds brandos.toml. The walk stops at the git root that
    contains `start` and never looks above $HOME; with no git root above `start`, only `start` itself is checked.
    None means today's lookup applies unchanged (BR-P0-03). // OQ-P0-02 assumption
    """
    if env := os.environ.get(CONFIG_ENV):
        return _config_root(env)
    here = Path(start or Path.cwd()).resolve()
    return next((folder for folder in _walk(here) if (folder / CONFIG_FILE).is_file()), None)


def company_root_beside(brands: Path) -> Path | None:
    """The company root when the brands folder was named (Store(brands=...) or BRANDOS_BRANDS) (FR-P0-06).

    Company settings come from the same place as the brands: BRANDOS_CONFIG's folder when set, else brands.parent
    when it holds brandos.toml, else None. Never discovers from the current folder. // OQ-P0-02 assumption
    """
    if env := os.environ.get(CONFIG_ENV):
        return _config_root(env)
    parent = Path(brands).resolve().parent
    return parent if (parent / CONFIG_FILE).is_file() else None
