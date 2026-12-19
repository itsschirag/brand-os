"""Where the program's own data lives: rules/, art/, studio/*.yaml and the brands/sample template.

Owned by lane A (packaging). In order: BRANDOS_HOME; the source checkout this package sits in (an editable install,
the plugin, tests); the copy a wheel carries in brandos/_data (FR-P0-02). // OQ-P0-09 assumption
"""
import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
PACKAGED = PACKAGE / "_data"  # filled by pyproject.toml's package-dir mapping when a wheel is built


def _is_home(folder: Path) -> bool:
    return (folder / "rules").is_dir() and (folder / "art").is_dir()


def program_home() -> Path:
    """BRANDOS_HOME when set, else the source checkout holding the brandos package, else the wheel's own data.

    With none of them present it returns the checkout path, so the caller's error names a folder and BRANDOS_HOME.
    """
    if env := os.environ.get("BRANDOS_HOME"):
        return Path(env)
    checkout = PACKAGE.parent
    if (checkout / "pyproject.toml").is_file() and _is_home(checkout):
        return checkout
    if _is_home(PACKAGED):
        return PACKAGED
    return checkout
