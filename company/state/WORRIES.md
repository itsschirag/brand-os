# WORRIES - maintained by the company. Open risks and unknowns, worst first.

1. **Approval policy is trust-based.** Any agent with shell can run `brandos approve` or edit `core.yaml`. Mitigated
   only by AGENTS.md and the frozen-surface registry (commit-time). Keep `brands/**` records frozen.
2. **Version drift (resolved in wave0, both 0.2.0):** still two files to bump by hand until Wave 1 single-sources it.
3. **Windows has no lock:** `store.py` skips `fcntl` on Windows (single-user only). Concurrent studio agents on
   Windows could race on brand writes.
4. **Lint/types unenforced** despite config; latent issues likely (see RESUME debt).
5. **No CI**, so the green ladder depends on someone running `company/run-gates.sh`.

6. **Migrations and hand-edit warnings:** a future schema migration rewrites core.yaml without a decision, so
   `edited_by_hand` would warn after it. No migration exists yet (schema 1 is first). Fix with a "migrated" decision
   outcome (models.py CR) when the first migration is written.
