# AGENTS.md – design-system-base

This repository is part of Open Conventions, a public, neutral standard. It defines the
design-system vocabulary, modes, outputs and checks that organisations adopt by vendoring a release.

## Commands

Tools come from the Nix dev shell (`nix develop` or direnv).

- `scripts/check` – the check gate: licences (REUSE), EditorConfig, Markdown, links and anchors,
  typos, JSON Schemas, the tests in `tests/` and the freshness of `dist/`. The dev shell builds the
  pinned Terrazzo with Nix (`nix/terrazzo.nix`, `DS_NODE_MODULES`), which the gate links as
  `node_modules/`; outside it, the gate installs Terrazzo once with `npm ci --ignore-scripts`.
  Green before every commit.
- `scripts/build` – rebuilds `dist/`, the release that design systems vendor, with `VERSION`,
  `CHANGELOG.md`, `spec/` and `docs/reference-tool.md`; commit the result.
- `vendir sync` – vendors the release of common, pinned to its tag in `vendir.yml`, into
  `external/common/`, where the tool and the build take `oc_release.py`, `oc_tools.py` and the
  manifest and findings schemas from, and the release of brand-base the same way into
  `external/brand-base/` for the manifest schema a brand release is checked against; never edit
  them. To try an unreleased change of common, point `vendir.yml` at `../common/dist` (or
  `../brand-base/dist`) for the time of the work: `scripts/check` then also compares the vendored
  copy with that folder; release it and pin the new tag before committing.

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

- Everything is written in English.
- Never name or show a real organisation, brand, person or customer; examples use the fictional
  "Example Co", reserved domains (`example.com`) and artwork drawn for this repository. Open
  standards, platforms and reference tools may be named.
- The vocabulary fixes names, never values; do not add sizes, colours or breakpoint values to it.
- `vocabulary/v1.json` and `schemas/v1/` are contracts: renaming or removing a name needs a new
  major version and first an entry in `deprecated` of the vocabulary (or a deprecated schema field
  that is still read).
- Requirements are outcomes (modes switch by selector and system setting), not techniques of one
  converter. How `ds.py` behaves (its limits, mechanics and command lines) goes into
  `docs/reference-tool.md`, not into `spec/` (decision 0031 of the project handbook).
- The pages for people follow
  [the look of our pages](https://github.com/openconventions/handbook/blob/main/docs/look.md):
  the head of a README, its sections and the emojis. `vendir sync` copies the logo from a release of
  `brand` into `external/brand/`; never edit it. It stays out of `dist/`.
- Every change goes into `CHANGELOG.md` under "Unreleased".
- Commit, push, tag and publish only on the operator's explicit instruction.
