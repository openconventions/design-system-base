# AGENTS.md – design-system-base

This repository is part of Open Conventions, a public, neutral standard. It defines the
design-system vocabulary, modes, outputs and checks that organisations inherit.

## Commands

Tools come from the Nix dev shell (`nix develop` or direnv).

- `scripts/check` – the check gate: licences (REUSE), EditorConfig, Markdown, links and anchors,
  typos, JSON Schemas. Green before every commit.
- `vendir sync` – vendors the release of common (`../common/dist` until it is published) into
  `external/common/`, where the tool and the build take `oc_release.py`, `oc_tools.py` and the
  manifest and findings schemas from, and the release of brand-base (`../brand-base/dist`) into
  `external/brand-base/` for the manifest schema a brand release is checked against; never edit
  them. `scripts/check` compares each with its `../<name>/dist` only while `vendir.yml` names that
  directory, not once the source is a git tag.

## Hard rules

- Everything is written in English.
- Never name or show a real organisation, brand, person or customer; examples use the fictional
  "Example Co", reserved domains (`example.com`) and artwork drawn for this repository. Open
  standards, platforms and reference tools may be named.
- The vocabulary fixes names, never values; do not add sizes, colours or breakpoint values to it.
- `vocabulary/v1.json` and `schemas/v1/` are contracts: renaming or removing a name needs a new
  major version and first an entry in `deprecated` of the vocabulary (or a deprecated schema
  field that is still read).
- Requirements are outcomes (modes switch by selector and system setting), not techniques of one
  converter. How `ds.py` behaves (its limits, mechanics and command lines) goes into
  `docs/reference-tool.md`, not into `spec/` (decision 0031 of the project handbook).
- Every change goes into `CHANGELOG.md` under "Unreleased".
- Commit, push, tag and publish only on the operator's explicit instruction.
