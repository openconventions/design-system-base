# AGENTS.md – design-system-base

This repository is part of Open Conventions, a public, neutral standard. It defines the
design-system vocabulary, modes, outputs and checks that organisations adopt by vendoring a release.

Read `.agents/handbook.md` first: it is the handbook of the project, vendored in
`external/handbook/`. Before you change a convention, read the
[roadmap](https://github.com/openconventions/handbook/blob/main/docs/roadmap.md) and the
[decisions](https://github.com/openconventions/handbook/blob/main/docs/decisions/README.md) too.

@.agents/handbook.md

## Commands

Tools come from the Nix dev shell (`nix develop` or direnv).

- `scripts/check` – the check gate: licences (REUSE), EditorConfig, Markdown, links and anchors,
  typos, JSON Schemas, the tests in `tests/` and the freshness of `dist/`. The dev shell builds the
  pinned Terrazzo with Nix (`nix/terrazzo.nix`, `DS_NODE_MODULES`), which the gate links as
  `node_modules/`; outside it, the gate installs Terrazzo once with `npm ci --ignore-scripts`.
  Green before every commit.
- `scripts/build` – rebuilds `dist/`, the release that design systems vendor, with `VERSION`,
  `CHANGELOG.md`, `spec/` and `docs/`; commit the result.
- `vendir sync` – vendors the release of common, pinned to its tag in `vendir.yml`, into
  `external/common/`, where the tool and the build take `oc_release.py`, `oc_tools.py` and the
  manifest and findings schemas from, and the release of brand-base the same way into
  `external/brand-base/` for the manifest schema a brand release is checked against; never edit
  them. To try an unreleased change of common, point `vendir.yml` at `../common/dist` (or
  `../brand-base/dist`) for the time of the work: `scripts/check` then also compares the vendored
  copy with that folder; release it and pin the new tag before committing.
- `scripts/release` – makes the release of the version in `VERSION` after the gate; `--dry-run`
  tries it, and only `--publish` pushes the tag and publishes.

## Shared parts

The release library `oc_release.py`, the code the tools share `oc_tools.py`, the manifest and
findings schemas and the specifications shared by every base live in
[common](https://github.com/openconventions/common). This repository vendors its release with vendir
into `external/common/`, pinned to a tag `vX.Y.Z`, and `scripts/check` verifies it against its
manifest.

Every release of design-system-base ships `tools/oc_release.py`, `tools/oc_tools.py` and
`tools/oc_publish.py`, the schemas of common in `schemas/common/v1/` and its specification in
`spec/common/`, so a vendored design-system-base needs nothing else. The release of brand-base is
vendored the same way into `external/brand-base/`, pinned to its tag. design-system-base ships its
manifest schema in `schemas/brand-base/v1/`, against which `ds.py` checks a brand release offline
([supported brand releases](spec/checks.md#supported-brand-releases)).

## Hard rules

- Artwork in examples is drawn for this repository.
- The vocabulary fixes names, never values; do not add sizes, colours or breakpoint values to it.
- `vocabulary/v1.json` and `schemas/v1/` are contracts: renaming or removing a name needs a new
  major version (before 1.0.0 a minor one). A name of the vocabulary first gets an entry in its
  `deprecated`; for a field of the configuration, one clear error names the new line.
- Requirements are outcomes (modes switch by selector and system setting), not techniques of one
  converter. How `ds.py` behaves (its limits, mechanics and command lines) goes into
  `docs/reference-tool.md`, not into `spec/` (decision 0031 of the project handbook).
- `vendir sync` copies the logo from a release of `brand` into `external/brand/`, only for the pages
  for people; it stays out of `dist/`.

## Deviations from the handbook

Deviations of this repository are in `repository.toml`.
