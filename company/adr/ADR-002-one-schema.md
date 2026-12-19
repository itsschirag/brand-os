# ADR-002: Every persisted shape lives in brandos/models.py

Status: accepted (CEO, 2026-12-19, after audit and CR-2 Amendment 1)
Date: 2026-12-19

## Context

Wave 1 adds three file formats (brandos.toml, company.yaml, a sub-brand core.yaml) and five lanes read them. If each
lane defines the shapes it loads, the CLI, the store and the config loader drift on field names and closed
vocabularies (roles, person types, reviewer kinds), and `brandos migrate` has no single list of what to upgrade.

## Decision

We define every persisted shape and closed vocabulary in `brandos/models.py`: `Core` (with `extends`, excluded from
dumps), `SubBrand`, `BrandRef`, `Config` and its parts, `Company`, `Person`, `Role`, `PersonType`, plus the data
constants `SCHEMA_VERSION`, `STATUS_ORDER`, `MAX_EXTENDS_DEPTH`. Loaders and file access live elsewhere
(`config.py`, `store.py`); `models.py` does no I/O.

## Consequences

- A lane that needs a new field or role files a CR against `brandos/models.py`; it never adds a local model.
- String literals for a role, status or reviewer outside `models.py` fail review.
- `tests/test_waist.py` pins defaults (Config() equals today's check constants), round-trips and rejections.
- Cost: `models.py` is a frozen choke point; every schema change in the wave queues through the CEO.

## Scope

- `brandos/models.py`

## Supersedes

none
