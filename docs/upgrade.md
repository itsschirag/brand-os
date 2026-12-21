# Upgrade

Your brand repo holds data; Brand OS is a dependency. Upgrading means installing a newer Brand OS, then bringing the
repo's files to its format if that changed. The output below is real. Folder paths are shortened to `...`. Counts
such as the number of rules change between versions.

## Versions

Brand OS uses semantic versioning: `MAJOR.MINOR.PATCH`.

- **Patch** (0.3.0 to 0.3.1): fixes only.
- **Minor** (0.3 to 0.4): new features. Before 1.0, a minor version may also change or remove things.
- **Major** (1.x to 2.0): changes that can break your files, scripts or settings.

Every version is listed in [CHANGELOG.md](../CHANGELOG.md). Read its "Changed" and "Removed" entries before you
upgrade. Pin the version your team uses, in CI too, so everyone runs the same one.

## File format versions

Each brand file says which format it uses, with `schema_version`. The current format is 1, and it is the first, so
there is nothing to migrate yet: `brandos migrate` exists so that later formats can be upgraded the same way.

| File | `schema_version` |
|---|---|
| `brands/<id>/core.yaml` | required |
| `brands/<id>/patterns.yaml` | required |
| `company.yaml` | required |
| `brandos.toml` | optional, 1 when left out |

A file newer than your Brand OS is refused, never misread:

```text
Error: .../acme-brand/brands/acme/core.yaml has schema_version 2, newer than this Brand OS reads (1); upgrade Brand OS
```

Older versions of Brand OS refuse files they do not understand in the same way. For example, 0.2.0 refuses a
sub-brand's `core.yaml`, because it does not know `extends`:

```text
Error: .../acme-brand/brands/acme-kids/core.yaml: strategy: Field required; voice: Field required; type: Field required; pairs: Field required; extends: Extra inputs are not permitted
```

So upgrade everyone who works on the repo, and CI, together.

A brand file with no `schema_version` is refused too. `brandos migrate` says:

```text
Error: .../acme-brand/brands/acme/core.yaml has no schema_version number
```

`brandos.toml` with `schema_version = 2` is refused by `brandos validate`:

```text
  ERROR   settings: .../acme-brand/brandos.toml: schema_version: Input should be 1
```

## brandos migrate

`brandos migrate` brings older files up to the current format, in place:

```bash
brandos migrate          # every brand and company.yaml
brandos migrate acme     # one brand's core.yaml and patterns.yaml
```

- It keeps each old file in `history/`, named `schema-<old version>-<file>.yaml`: in the brand's own `history/`
  folder, or for `company.yaml` in `history/` at the repo root.
- It checks every upgraded file before writing any, so a failure changes nothing.
- It refuses a file newer than your Brand OS, with the error above, and exits 1.
- It does nothing when the files are current:

```text
Every file is current; nothing changed.
```

`migrate` does not touch `brandos.toml`, and does not check it. `brandos validate` checks its `schema_version`.

## Steps

1. Read the [CHANGELOG](../CHANGELOG.md) from your version up to the new one.
2. Install the new version, such as `pip install 'brandos==0.5.0'`, and change the pin in
   `.github/workflows/brand.yml` to match. Brand OS is not on PyPI yet: until it is, install from a copy of the
   repository at that version, with `pip install ./brand-os` (or `pip install './brand-os[mcp]'` for the server).
3. Run `brandos migrate`.
4. Run `brandos validate`.
5. Commit the changed files and anything new in `history/`.

## From 0.4.0 to 0.5.0

- Upgrade everyone and CI before the first project. 0.5.0 writes projects, submissions, decisions, memory and
  exceptions; 0.4.0 does not know them, so a person or a CI job still on 0.4.0 does not check them. Change the pin in
  `.github/workflows/brand.yml`, update the plugin, then start using projects.
- Your files keep `schema_version: 1`; `brandos migrate` changes nothing and lists the project files as current:

```text
Current (schema_version 1): acme/spring project, history, patterns and exceptions; 1 submissions with 1 revisions and their decisions
Current (schema_version 1): acme memory/index.yaml
Every file is current; nothing changed.
```

- Add `.brandos-tmp/` to your repo's `.gitignore` (a new `brandos init` does it): submitted files are staged there
  before they are stored.
- Projects need `company.yaml` with the people in it, and a role for each: deciders are `founder`,
  `creative-director` or `brand-manager`.
- New commands: `brandos project new` and the other project commands, `brandos submit`, `brandos submissions`,
  `brandos submission show` and the decisions, and `brandos exception add`, `list` and `end`. `brandos review`
  takes `--project` and `--as`. Nothing you used before was removed.

## From 0.3.0 to 0.4.0

- Upgrade everyone and CI before the first change set. 0.4.0 writes change sets (`propose_changes`) and decisions
  with `changes`. 0.3.0 refuses both, by key name, so a person or a CI job still on 0.3.0 cannot read the repo once
  one exists. Change the pin in `.github/workflows/brand.yml`, update the plugin, then start using the builder.
- Your files keep `schema_version: 1`; `brandos migrate` changes nothing.
- New folders a person may add: `brands/<id>/rivals/` and `brands/<id>/logo/`. Commit them like `core.yaml`.
- `brandos validate` now also warns about rivals and checks the logo once there is one: a wrong colour or an
  unreadable file fails it; a missing version, an unset size or a parent's logo only warns.
- New commands: `brandos builder steps` and the other builder commands, `brandos rival add`, `brandos rival example`,
  `brandos logo add`, `brandos logo size`, `brandos patterns start` and `brandos book`.
  Nothing you used before was removed.

## From 0.2.0 to 0.3.0

- Your files already have `schema_version: 1`, so `brandos migrate` changes nothing.
- The MCP server is now an extra. From a source checkout, `pip install -e ".[dev]"` still installs it; otherwise use
  `pip install 'brandos[mcp]'`.
- With the plugin, the folder Brand OS uses can change: it no longer forces `.brand-os/brands` in the project folder.
  A company repo (a `brandos.toml` up to the git root) wins, and a `.brand-os/brands` in a parent folder is now
  found. `brandos validate` prints the folder it used; check it once after upgrading.
- New commands: `brandos init`, `brandos brand new`, `brandos review` and `brandos migrate`. `brandos validate`
  with no brand now checks every brand and the company files. Nothing you used before was removed.
