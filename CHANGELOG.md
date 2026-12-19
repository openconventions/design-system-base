# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Repository scaffold: dev shell, check gate, licences (REUSE), agent instructions.
- Specification 0.1.0 (draft): contents, vocabulary, modes, outputs, checks and versions.
- The vocabulary as data (`vocabulary/v1.json`) and the JSON Schema v1 of the configuration.
- Offline validation of every specification example against its schema.
- Reference pipeline `tools/ds.py`: `install` puts the pinned Terrazzo into `.ds-tools/` of a
  design system (instead of copying package files to its root); `check` verifies the vendored
  base and brand release (including the brand manifest's `brand`, `fonts` with their style and
  weight, and `RIGHTS.md`) and every brand release a `brand` modifier reads, validates the
  configuration and `VERSION`, lints token names (lower-case ASCII segments) and modifiers against
  the vocabulary, refuses token names that collide in CSS or flat values, checks that
  every colour has an sRGB value, checks every `content.on-<x>` for its fill and pair, contrast in
  every permutation with alpha compositing and the scales; `build` writes `json/tokens.json`,
  `json/contrast.json`, `css/tokens.css`, `ts/tokens.ts`, `json/fonts.json` and `css/fonts.css`
  with the shipped font files and the brand's `brand/RIGHTS.md`, and `catalog/index.html` (type
  specimen in the brand fonts, default permutation, values escaped for CSS and HTML) with a
  manifest validated against the handbook-base schema and `SHA256SUMS`; it replaces only an empty
  folder or an earlier release of the same name and never the sources, the brand release or the
  base; `build --check` compares a fresh build. Terrazzo warnings are passed on.
- Terrazzo 2.11.0 pinned in `package.json` and `package-lock.json`; `ds.py` checks the exact
  version of every Terrazzo package; Node.js in the dev shell.
- `scripts/build` writes `dist/`, the release of this base for vendoring, with the release
  manifest schema of handbook-base, and refuses to replace a foreign folder; the gate checks that
  `dist/` is fresh and runs the tests with the fictional Example Co fixture, whose brand release
  has the shape brand-base produces.
- Vocabulary: `border.width`, `border.width-strong`, `font.size.<step>`,
  `font.line-height.<step>`, `font.weight.light` … `font.weight.bold`, `opacity.disabled`,
  `opacity.subtle`, `opacity.scrim` and `breakpoint.compact` … `breakpoint.wide`; a state, and an
  own `x-` variant or state, may follow every role (`surface.default.hover`,
  `surface.raised.x-glass`).

### Changed

- Configuration schema: `name` is the release name `<owner>/<repository>`; new `title` for the
  display name and `over` for contrast pairs with a translucent background; `fonts` is no longer
  an output to configure, `json/fonts.json` is written whenever the brand ships font files.
- Specification: the resolver needs a set `semantic`; the semantic tier is that set plus what
  modifier contexts declare that no other set does; every token under `color` (the brand's
  palette, contexts and roles) is primitive wherever it is declared, so a `brand` modifier can
  switch between brands with different palettes; every brand is then a context of it, without a
  set `brand`, and its contexts read only files of verified brand releases; brand names come only
  from brand releases, the resolution order names only sets and modifiers, and sources are
  inline tokens or plain relative JSON paths; switching by nearest
  attribute and the system settings per context, with the nesting limit of the reference
  pipeline as an informative note; contrast compositing, sRGB
  fallback, the colour, fill and scale checks are spelled out; flat values keep alpha
  (`#rrggbbaa`, also in gradient stops) and leave compositing to platforms that need opaque
  colours; `json/fonts.json` comes from the brand manifest's `fonts`, with `css/fonts.css` and
  `brand/RIGHTS.md` beside it; `VERSION` lives next to `design-system.json`; the reference
  pipeline is described.
