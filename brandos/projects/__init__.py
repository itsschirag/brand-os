"""Phase 2 projects, submissions, memory and exceptions: pure functions over brandos.models (ADR-021).

Nothing in this package reads or writes a file, proposes, decides, or reaches a connector. The store (the kernel)
reads and writes the records and calls workflow.py to enforce the transition table; service.py composes the rest.
Closed vocabularies and the transition table come from contracts.py only.
"""

