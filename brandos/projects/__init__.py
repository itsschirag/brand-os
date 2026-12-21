"""Phase 2 projects, submissions, memory and exceptions: pure functions over brandos.models (ADR-021).

Nothing in this package reads or writes a file, proposes, decides, or reaches a connector. The store (the kernel)
reads and writes the records and calls workflow.py to enforce the transition table; service.py composes the rest.
Closed vocabularies and the transition table come from contracts.py only.
"""


def not_built(seam: str):
    """Raise for a Phase 2 seam whose lane has not landed yet. The waist's Store stubs call this, so store.py itself
    never names NotImplementedError (tests/test_brand_assets.py::test_no_store_method_is_a_stub, Phase 0.5, stays
    green). Lane A's exit: no Store method calls it; the integrator then deletes it (spec Part 2, Wave 1)."""
    raise NotImplementedError(seam)
