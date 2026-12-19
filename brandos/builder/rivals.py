"""Rival reference sets (FR-BB-11). Lane D. The store reads and writes the records (ADR-009)."""
from ..models import Core, Rival


def rival_warnings(core: Core, rivals: list[Rival]) -> list[str]:
    """What `brandos validate` warns: a rival folder whose name matches no competitor, a competitor with no rival
    folder, and a rival whose lead colour differs from its competitor entry (FR-BB-11)."""
    raise NotImplementedError("lane D: FR-BB-11")
