# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Repository scaffold: dev shell, check gate, licences (REUSE), agent instructions.
- Specification 0.1.0 (draft): contents, vocabulary, modes, outputs, checks and versions.
- The vocabulary as data (`vocabulary/v1.json`, without a version of its own: the base
  release's version is the only one) and the JSON Schema v1 of the configuration.
- Offline validation of every specification example against its schema.
- Reference pipeline `tools/ds.py`: `install` puts the pinned Terrazzo into `.ds-tools/` of a design
  system (instead of copying package files to its root); `check` verifies the vendored base and
  brand release (including the brand manifest's `brand`, `fonts` with their style and weight, and
  `RIGHTS.md`) and every brand release a `brand` modifier reads, validates the configuration and
  `VERSION`, lints token names (lower-case ASCII segments) and modifiers against the vocabulary,
  refuses token names that collide in CSS or flat values, checks that every colour has an sRGB
  value, checks every `content.on-<x>` for its fill and pair, contrast in every permutation with
  alpha compositing (from the shipped `hex` when given, which must match the sRGB components within
  one step, as in brand-base) and the scales; `build` writes `json/tokens.json`,
  `json/contrast.json`, `css/tokens.css`, `ts/tokens.ts`, `json/fonts.json` and `css/fonts.css` with
  the shipped font files and the brand's `brand/RIGHTS.md`, and `catalog/index.html` (type specimen
  in the brand fonts, default permutation, values escaped for CSS and HTML) with a manifest
  validated against the handbook-base schema and `SHA256SUMS`; it replaces only an empty folder or
  an earlier release of the same name and never the sources, the brand release or the base; `build
  --check` compares a fresh build. Terrazzo warnings are passed on.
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
- Extension points along the extension model of handbook-base, listed in `spec/README.md` with
  what is deliberately not extensible.
- `extensions.md`: own names are listed as `- x-name: reason`, the reason also on indented
  continuation lines; `ds.py check` reports own names of the tokens and the resolver that are not
  listed, entries without a reason or listed twice, and warns about listed names that are not
  used.
- Own system settings: `systemSettings` in `design-system.json` lets an own modifier's context, or
  an own context of a reserved modifier, follow a media feature such as
  `(prefers-reduced-transparency: reduce)`; a media feature switches only one context, and
  `json/tokens.json` lists the system setting of every context (`systemSettings`) for platforms
  without CSS.
- Licences travel with releases: `design-system.json` names its `licence` (SPDX identifier or
  `LicenseRef-…`, text in `LICENSES/` of the repository) and `copyright`; `ds.py build` writes the
  licence texts (also of the brand and of shipped fonts) to `LICENSES/` and a `REUSE.toml` into the
  release, with the copyright and licence of each font for its files and the brand's for
  `brand/RIGHTS.md`; `ds.py check` requires the brand manifest's `licence`, `copyright` and each
  shipped font's `copyright` when the brand ships fonts, and `json/fonts.json` carries them; a
  copyright is one non-blank line or a list of them for several holders, as in brand-base, and
  `REUSE.toml` names every holder;
  `scripts/build` puts the Apache-2.0 and CC-BY-4.0 texts and a `REUSE.toml` into `dist/`.
- Placement `separate` or `embedded` (`placement` in `design-system.json`; the old name
  `profile` is still read with a warning to rename it, both at once are an error). Embedded: one
  version source `design/VERSION`; the design system reads the embedded
  brand built into the product's `dist/brand/` (also in a `brand` modifier) and is built into the
  product's `dist/design-system/`; `ds.py check` requires an embedded design system in `design/`.
- `ds.py build` without `--out` builds into `dist/` (separate) or the product's
  `dist/design-system/` (embedded).
- Adoption by agents: `ds.py init <dir>` writes a minimal design system on the vendored brand
  release that `check` and `build` pass at once (configuration,
  `VERSION` 0.1.0, a resolver with the sets `brand`, `primitive` and `semantic` and the modifier
  `colorScheme`, with `dark` only for a brand with a dark context, semantic tokens read from the
  brand's roles with their contrast pairs in `.tokens.json` files, `CHANGELOG.md` with an entry
  for `VERSION`, `extensions.md`, the licence texts in `LICENSES/` with a placeholder for a text
  it does not ship, `REUSE.toml` with `precedence = "closest"`, the `.gitignore` line for
  `.ds-tools/`, `.gitattributes` with `* text=auto eol=lf` and a section "Commands" in
  `AGENTS.md`, written or appended once); `--licence` and `--copyright` are required, as in the
  `init` of the other bases, and `--name`, `--title`, `--brand`, `--embedded` and `--force`
  (missing files only) optional; it never replaces a file.
  `check` warns about a licence text that is still the placeholder.
- `--json` for `init`, `install`, `check` and `build` (also `--check`): one JSON object on stdout
  in the findings format shared by the Open Conventions tools (level, where, message and a hint
  for every error an adopter can fix), with exit code 0 without errors, 1 with errors and 2 for a
  usage error or when the tool could not run; paths in findings are relative to the target
  folder where possible (`../` for the product of an embedded design system), and a usage error
  names `ds.py` or `ds.py <command>` as `where`. Without `--json`, every finding is one line
  `<level>: <where>: <message>` on stderr with an indented `hint:` line, as the tooling contract of
  handbook-base describes, usage errors of the command line included. The findings schema of
  handbook-base is vendored and shipped in `dist/schemas/handbook-base/v1/`; the tests validate
  the output against it offline.
- README: who it is for and what one gets, the requirements (Python 3.11+ with `jsonschema` 4.18+,
  Node.js 20.12+), the steps by hand, then the agent path with the adoption skill of handbook-base,
  then the optional extension points; the terms link the glossary of handbook-base.
- `spec/products.md` for front-end developers: both forms of the token grammar, the mapping from
  the brand's roles to design-system tokens, a page that uses `css/tokens.css` with `data-theme`,
  and why the prefix is `--ds-` and how two design systems on one page avoid collisions.
- Deprecation that reaches products: `deprecated` (`{name: replacement}`) in the vocabulary, with
  a warning in `check` for a token that uses such a name; a token's `$deprecated` stays in
  `json/tokens.json` and becomes `@deprecated` in `ts/tokens.ts` and a comment in
  `css/tokens.css`; `build --since <previous dist>` fails for a token removed without a major
  version (a minor before 1.0.0) or without a `$deprecated` in the previous release, and for a
  major version without a section Migration in its changelog entry.
- `check` and `build` require an entry for `VERSION` in `CHANGELOG.md` next to it.
- Help texts for every command and argument of `ds.py`.
- `dist/` carries `VERSION`, `CHANGELOG.md` and `spec/`, so a vendored release has its
  documentation.
- Windows: files are written with LF line endings, stdout and stderr and the output of
  subprocesses are UTF-8, `npm` and `node` are found with `shutil.which` (`npm.cmd`), and Terrazzo
  gets file URLs for its tokens and output folder.
- `ds.py check` enforces the required contents of `spec/contents.md`, listed there under "What
  the check verifies": the colour roles `surface.default`, `content.default`, `border.default`,
  `action` and `brand`, the intents `info`, `success`, `warning` and `danger`, focus colour, width
  and offset, `font.body` and `text.body`, `space`, `size.target-min`, `radius`, `border.width`,
  `duration` and `easing`, at least one modifier and a `$description` on every semantic token;
  each missing one is an error with a hint.
- An own minimum ratio per contrast pair (`minimum` in `contrast.pairs`, such as 7 for body
  text), which raises the level's ratio and is an error below it.
- `build --since` takes a name map for a first migration (a JSON file of old CSS variables or
  token names and the new tokens they became), alone or next to the previous release: mapped
  names count as renamed, not removed (still only in a major version when a previous release is
  given), every new token must exist and the section Migration of the version's changelog entry
  must name each old name with its new token on one line; `--since` may be given twice.
- The fixture's brand release has an own brand role `x-loyalty` with its contrast pair
  (`$extensions` `io.github.openconventions.contrast`: 4.5 against the background; brand-base,
  decision 0027 of the project handbook), which the fixture's `x-loyalty.text` reads; brand
  roles stay primitive tokens under `color.role`, which the name lint and the tiers accept.

### Changed

- Documentation: `README.md` follows the shared outline of the Open Conventions READMEs and says
  what the outputs are (CSS variables, and flat values in `ts/tokens.ts` for platforms without
  CSS) instead of promising more; what `init` writes stays in `docs/reference-tool.md#init`, which
  now names the `dark` context and `VERSION` 0.1.0, and the vendoring of common and brand-base
  moves to `AGENTS.md`. `spec/README.md` has the sections Principles, Documents, Extension model
  (formerly "Extension points", anchor `#extension-model`) and Reference tool, like the other
  bases, and its list of what is deliberately not extensible gives each reason in the present
  tense. `ds.py` is called the reference tool everywhere; `spec/outputs.md` names its section on
  tools "Tools".

- `ds.py` uses the shared code of common, `oc_tools.py`, instead of its own copies (decision 0031
  of the project handbook): the findings model (with its adapter that shows a path relative to
  the target), its text and JSON output, the parser that reports a wrong command line, the WCAG
  contrast ratio (the same as `brand.py` computes), SemVer order and breaking versions,
  `REUSE.toml`, the licence placeholder and the comparison of a rebuild. `scripts/build` ships
  `tools/oc_tools.py` next to `oc_release.py`. Commands, findings and outputs are unchanged.
- `ds.py` exits with 2, not 1, when it cannot run: Terrazzo missing or of another version,
  Node.js or npm missing, an unreadable `design-system.json`, a base that differs from its
  manifest.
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
- The shared parts come from the repository `common` (decision 0026 of the project handbook) instead
  of copies of handbook-base: its release is vendored with vendir into `external/common/`
  (`vendir.yml`, `vendir.lock.yml`; a directory source `../common/dist` until common is published),
  replacing `external/handbook-base/` with `VENDORED` and `SHA256SUMS`, and `scripts/check-local`
  verifies it against its manifest and against `../common/dist`. `ds.py`, `scripts/build` and the
  tests take `oc_release.py` and the manifest and findings schemas from there; the release ships
  them as `tools/oc_release.py` and in `schemas/common/v1/` (before: `schemas/handbook-base/v1/`),
  and the specification of common in `spec/common/`, whose links to the schemas go to
  `schemas/common/v1/`. Links to the release contract, the tooling contract, the extension model,
  the glossary and the conformance language point to common. The root `REUSE.toml` uses
  `precedence = "closest"`, so the `REUSE.toml` of the vendored release stays in charge of its
  files.
  The dev shell has vendir. Each copy in `spec/common/` of the release starts with a note that it is
  a copy of common in its version, and the specification of the release links the documents of
  common there (`external/common/spec/` in this repository, rewritten by `scripts/build`). The
  comparison of `external/common/` with `../common/dist` runs only while `vendir.yml` names that
  directory.
- Tests show that `ds.py init` reports a licence placeholder only for a text it writes, not for one
  it keeps, and that the placeholder of a `LicenseRef-…` licence gives no spdx.org link.
- The vendored release of common has the interface of checks with its trust model,
  `oc_release.py --help`, `verify` of several folders and `verify` reporting symbolic links in a
  release.
- `ds.py init` writes the required contents too: next to the colours read from the brand's
  roles, `border.default` and a text colour per intent from starter colours that reach 4.5 : 1 on
  the brand's backgrounds (in `primitive.tokens.json`, with their contrast pairs), and starter
  values for type (the brand's typeface), spacing, the minimum target size, radius, border width,
  focus and motion, each marked for the organisation to change.
- The output `react` is no longer in the configuration schema or in `spec/outputs.md`: it was never
  built, and the MAY outputs are frozen; `spec/README.md` says that a React wrapper could come later
  as a MAY output in a minor version of this base.
- The configuration schema offers only the outputs `ds.py` builds (`json`, `contrast`, `css`, `ts`,
  `catalog`; decision 0031 of the project handbook): `tailwind`, `shadcn`, `swift`, `compose`,
  `android`, `flutter` and `icons` are gone from the schema, from `spec/outputs.md` and from
  `spec/README.md`, so `ds.py` no longer needs a check of its own for an output it does not build;
  the hint of `outputs` names the outputs it builds. A test keeps the schema's outputs and the
  outputs `ds.py` builds (`OUTPUTS`, with the file of each) equal; a further output comes in a minor
  version together with its build.
- `ds.py` checks a brand release against the manifest schema of brand-base (with that of common it
  references, offline) instead of the release manifest schema of common and a check of its own for
  `brand`, and requires its `standard` to be `openconventions/brand-base` in a supported version,
  `>=0.1.0 <0.2.0`, stated in `spec/checks.md` under "Supported brand releases": one minor version
  of brand-base at a time, that of the vendored brand-base up to its next minor version (a test
  keeps both equal). A brand release of another standard, of another version or with a manifest
  outside the schema is an error with a hint, in `check`, `build`, `init` and for every brand
  release a `brand` modifier reads (located at its folder with a trailing `/`, like `brand`); a
  version that is no semantic version is the schema's error, a version below the range asks for
  the brand to be built again, and of the alternatives of an `anyOf` or `oneOf` the error names
  the closest one. The release of brand-base is vendored with vendir into `external/brand-base/`
  (a directory source `../brand-base/dist` until brand-base is published), `scripts/check`
  verifies it like that of common and requires the schemas of common it ships to equal
  `external/common/`'s, and the release ships its manifest schema in `schemas/brand-base/v1/`.
  The checks of the brand's fonts no longer repeat what that schema guarantees (the form of the
  brand's licence and copyright, a list of fonts with family, style and licence). Without
  jsonschema 4.18 or later the tool says that it needs that version with `referencing`. The
  Markdown and link checks of `scripts/check` skip `external/`, whose releases are checked where
  they are built.
- The specification keeps formats, meaning and interfaces; how `ds.py` behaves moves to
  `docs/reference-tool.md`, shipped in `dist/docs/` and linked from `spec/README.md` and the README
  (decision 0031 of the project handbook): the command lines, how `install` pins Terrazzo in
  `.ds-tools/`, what `init` writes, the options of `build`, how `ds.py` finds `npm` and `node`, and
  how it writes the selectors of `css/tokens.css` (formerly a note in `spec/modes.md`). The section
  Reference pipeline of `spec/outputs.md` says what any tool for design systems offers. The
  behaviour of the tool is unchanged.
