# WORRIES - maintained by the company. Open risks and unknowns, worst first.

1. **Approval policy is trust-based.** Any agent with shell can run `brandos approve` or edit `core.yaml`. Mitigated
   only by AGENTS.md and the frozen-surface registry (commit-time). Keep `brands/**` records frozen.
2. **Version drift:** `pyproject.toml` says 0.1.0, `.claude-plugin/plugin.json` says 0.2.0. Pick one source of truth.
3. **Windows has no lock:** `store.py` skips `fcntl` on Windows (single-user only). Concurrent studio agents on
   Windows could race on brand writes.
4. **Lint/types unenforced** despite config; latent issues likely (see RESUME debt).
5. **No CI**, so the green ladder depends on someone running `company/run-gates.sh`.
