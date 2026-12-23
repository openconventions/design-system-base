# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.1] - 2026-12-23

### Fixed

- `ds.py` runs no Terrazzo from a `.ds-tools/` that is in Git: its code comes from `install`, never
  from a commit.
- `check` also names a licence placeholder that `handbook.py init-repository` wrote.
- `oc_publish.py` refuses a `dist/` that is not completely in Git (common 0.5.1).

## [0.6.0] - 2026-12-23

### Changed

- That a rebuild of the same tag gives the same files is a recommendation now, no longer a duty of the
  check gate. The tool and the releases stay as they are.
- The manifest schema comes from brand-base 0.5.0; it did not change.

## [0.5.0] - 2026-12-22

The same names as in every base, and a brand may be newer than the design system.

### Migration

- In `design-system.json`, first rename `name` to `release`, then `title` to `name`, and write
  `"prefix": { "css": "ds" }` as `"cssPrefix": "ds"`. A `profile` becomes `placement`. `ds.py` names
  the lines to write.
- In scripts, `ds.py init --name` is `--release` now, and `--title` is `--name`.
- Vendor the release, run `check`, build again and commit `dist/`. The tokens stay the same, so
  products change nothing. Do so before or together with a brand built with brand-base 0.4.0.

### Added

- An own system setting may join media features by `and` or by `or` and compare a width, such as
  `(pointer: coarse) or (width < 40rem)` for `touch` of `platform`.
- `spec/modes.md` shows high contrast with other values per colour scheme.
- `docs/quick-start.md` has the entries for `vendir.yml`, the way without vendir and the packages to
  install without Nix; `ds.py` names them where one is missing. The release ships the page.
- `init` accepts a folder that also holds `vendir.yml` and `vendir.lock.yml`, so it follows
  vendoring without `--force`.

### Changed

- The configuration calls the name of the release `release`, the display name `name` and the prefix
  of the CSS variables `cssPrefix`, as the other bases do (common 0.5.0).
- A brand is no longer refused because it is newer: `ds.py` ignores fields of its manifest that it
  does not know, warns about a brand built with a newer brand-base and refuses only a newer major
  version.
- A missing section of the changelog is a warning in `check` and an error in `build`.
- The specification no longer carries a version of its own; the release has one.
- This repository follows the handbook of the project, vendored in `external/handbook/`: a
  declaration in `repository.toml`, the same check gate as the other repositories and Git hooks.

### Removed

- `profile`, the old name of `placement`.

## [0.4.0] - 2026-12-22

Own focus colours pass, `init` is light only unless asked, a release script and brand-base 0.3.

What to do: nothing breaks. Vendor this release before a brand built with brand-base 0.3.0, or both
together: the release before this one refuses such a brand.

### Added

- `scripts/release`, written by `init` for a design system in a repository of its own, makes a
  release with `oc_publish.py` of common: a clean tree, the check gate, the notes from the changelog,
  a ZIP of `dist/` and the signed tag. Only `--publish` pushes the tag and creates the GitHub
  release. An existing design system copies the lines from `docs/reference-tool.md` and deletes its
  own script.
- Brand releases built with brand-base 0.3 are supported, those of 0.1 and 0.2 still are. A font that
  the brand marks `web: false` stays out of the design system, and its `unicodeRange` goes into
  `fonts.css` and `json/fonts.json`.

### Changed

- `init` writes a light scheme only, and warns where the brand has a dark context; `--dark` adds the
  dark scheme. Before, every brand with a dark context gave its products one that nobody had asked
  for. An existing design system does not change.
- `spec/products.md`: a page with only a light design sets `data-theme="light"`, and a print style
  that sets only `color-scheme` still prints the dark tokens.
- Only a major version after an earlier release needs a section Migration (`spec/checks.md`).
- The README is shorter and starts with the logo, what this repository is, for whom and how to
  start; its sections follow the order of every repository of the project (decision 0034 of the
  project handbook). The way without an agent moved to
  `docs/quick-start.md`.
- The pages in `docs/` have one emoji in the title and in every second-level heading, each with one
  meaning. The links of their headings change, for example `#css` to `#-css`; the links in the
  specification follow.
- The logo is vendored from the release of `brand` into `external/brand/`, only for the README; it
  is no part of the release.

### Fixed

- An own variant of a role that shares its name with a state, such as `border.focus.x-on-action`, the
  focus ring on a filled control that `spec/products.md` recommends, is no longer refused.
- `LICENSES/<licence>.txt` of a release is the general text of the brand release, no longer the text
  of the first font with the notice of its holder.

## [0.3.0] - 2026-12-22

A much smaller tokens.css with the same values, and valid font names from init.

### Changed

- `css/tokens.css` repeats only what changes: each group of tokens that the same modifiers change has
  its own rules, instead of every varying token in the rules of every combination of all modifiers.
  The values an element gets stay the same; an example with `colorScheme`, `contrast`, `motion` and
  `platform` shrinks from 235 KB to 15 KB. A design system that left `contrast` or `motion` to its
  products because of the size can now declare them.
- `init` writes a `.gitattributes` that also keeps the bytes of vendored and built releases and of
  licence texts; an existing design system adds the lines of `spec/common/releases.md` (line endings)
  and runs `git add --renormalize .` once.
- common 0.3.0 and brand-base 0.2.1.

### Fixed

- `init` takes the names out of the quotes of the brand's `fallback` list, such as `"Segoe UI"`; they
  were quoted twice in every output, which is invalid CSS. In an existing design system, remove the
  inner quotes in `font.body` of the semantic tokens and build again.
- The comments of `css/tokens.css` are the token's own description, no longer the one of a token it
  refers to, and stand once per token instead of before every part of a text style.

## [0.2.0] - 2026-12-21

Less ceremony: core contents are warnings except what a CSS product needs for focus and contrast;
Terrazzo as a Nix package, a configurable output folder and a translation table.

### Added

- `nix/terrazzo.nix`: the pinned Terrazzo as a Nix derivation (`importNpmLock.buildNodeModules`
  of nixpkgs, without install scripts), shipped with the release. `ds.py` takes Terrazzo from
  `DS_NODE_MODULES` first, so `ds.py check` and `build --check` run offline, also in `nix flake
  check` of a separate design system; the dev shell of this base uses it instead of `npm ci`.
- `out` in `design-system.json`: the folder `build` writes to without `--out`, for a product whose
  `dist/` is ignored build output.
- A context of the reserved modifier `platform` may follow a system setting, such as `touch` with
  `(pointer: coarse)`.
- A name map of `build --since` may map an old name to `null` when it has no token any more, such
  as a value that moved into a product.
- `docs/translation.md`: shadcn/ui, Material 3, Tailwind CSS and Radix Colors next to vocabulary
  v1, with what `selected` means; shipped with the release.
- `spec/products.md`: the brand's `focus-on-brand`, focus rings with an offset, a recipe for
  Tailwind CSS v4 (`@theme inline`), a drift test, and `data-theme` next to class-based themes.
- A font's own licence text (`licenceText` of brand-base 0.2.0) is copied and listed.

### Changed

- Brand releases built with brand-base `>=0.1.0 <0.3.0` are supported: brand-base 0.2.0 adds only
  optional fields, so its manifest schema reads the manifests of 0.1 too. Dropping a minor version
  of brand-base stays a breaking change; supporting one whose schema reads the earlier manifests is
  a minor one.
- Less ceremony (decision 0032 of the project handbook): the contents that `spec/contents.md`
  required beyond the DTCG source, the tiers, the `on-` pairs and `$deprecated` are core contents
  that the check warns about, except `surface.default`, `content.default`, `border.focus` and
  `focus.width` with the `css` output, which products need for their page and focus ring; a missing
  `$description`, an own name missing in `extensions.md`, a scale out of order and a missing line in
  the section Migration for the name map are warnings instead of errors.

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

[Unreleased]: https://github.com/openconventions/design-system-base/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/openconventions/design-system-base/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/openconventions/design-system-base/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/openconventions/design-system-base/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/openconventions/design-system-base/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/openconventions/design-system-base/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/openconventions/design-system-base/releases/tag/v0.1.0
