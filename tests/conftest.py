"""Shared test setup. Integrator-owned and frozen (CR-2 Amendment 1); lanes change it only by CR.

Every test starts without BRANDOS_CONFIG or BRANDOS_HOME from the developer's shell, so company-root discovery and
the program data folder never depend on the machine (spec Part 2 hazards; CEO decision 6c).
"""
import pytest


@pytest.fixture(autouse=True)
def _no_machine_overrides(monkeypatch):
    for name in ("BRANDOS_CONFIG", "BRANDOS_HOME"):
        monkeypatch.delenv(name, raising=False)
