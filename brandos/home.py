"""Where the program's own data lives: rules/, art/, studio/*.yaml and the brands/sample template.

Owned by lane A (packaging). Today this is the source checkout, which is what an editable install and the plugin
use. A wheel installed without -e must also find its data here (FR-P0-02). // OQ-P0-09 assumption
"""
import os
from pathlib import Path


def program_home() -> Path:
    """BRANDOS_HOME when set, else the folder holding the brandos package (the source checkout).

    Lane A extends this for a non-editable install (FR-P0-02) without changing the signature.
    """
    return Path(os.environ.get("BRANDOS_HOME") or Path(__file__).resolve().parent.parent)
