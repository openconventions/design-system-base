# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.1] - 2026-12-21

Ships common 0.2.0 and checks brand releases against brand-base 0.1.1.

### Changed

- Ships the next release of common: `oc_release.py verify` checks a release vendored in part
  (`--vendir`), and findings may carry an `aspect`.

## [0.1.0] - 2026-12-20

### Added

- The design-system format (`spec/`): semantic tokens with one vocabulary (`vocabulary/v1.json`),
  modes that switch by selector and system setting, products, outputs and checks, in the DTCG
  format 2025.10 with its resolver module.
- Outputs: CSS custom properties for the web and flat values (`ts/tokens.ts`) for other platforms.
- Checks of names, modes, colours and contrast, scales and extensions; brand releases are checked
  against the manifest schema of the supported brand-base release.
- The JSON Schema v1 of the design system's configuration.
- `tools/ds.py`, the reference tool on the pinned Terrazzo: `init`, `install`, `check` and `build`;
  documented in `docs/reference-tool.md`.

[Unreleased]: https://github.com/openconventions/design-system-base/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/openconventions/design-system-base/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/openconventions/design-system-base/releases/tag/v0.1.0
