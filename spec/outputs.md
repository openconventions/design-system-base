# Outputs

A design-system release follows the [release contract][releases] of common. Its outputs
live in `dist/<platform>/` and are listed in the manifest.

[releases]: ../external/common/spec/releases.md
[reuse]: https://reuse.software/spec-3.3/

| Output | Level | Content |
| --- | --- | --- |
| `json/tokens.json` | MUST | The semantic tokens of every permutation, aliases resolved, with the modifiers, their contexts and the system setting each context follows (`systemSettings`, fixed and own), so platforms without CSS switch the same way. |
| `json/contrast.json` | MUST | Every checked pair with its ratio per permutation. |
| at least one platform output | MUST | One of the outputs below, for the platforms the products use. |
| `css/tokens.css` | MUST for web products | CSS variables of the semantic tokens with the prefix `--ds-` (configurable), every mode switchable as in [modes](modes.md). |
| flat values | MUST for platforms without modes (React Native, e-mail, PDF, canvas) | Values per permutation: numbers without units (px, with `rem` at 16 px; ms), absolute line heights, one font family per weight, hex colours with their alpha (`#rrggbbaa` when translucent, also in borders, shadows and gradient stops), easings as Bézier tuples. A platform that needs opaque colours (e-mail) composites translucent ones over `surface.default` itself. The reference tool writes `ts/tokens.ts`. |
| `json/fonts.json` | MUST if the brand ships web fonts | Family, weight, style, file, SHA-256, licence and copyright of every shipped web font (and its `licenceText` and `unicodeRange` where the brand gives one), read from the `fonts` of the brand release's manifest, with the brand's `licence` and `copyright`; the files and their licence texts are copied to the same paths in this release. Fonts the brand may not redistribute have no file and are not listed, nor are those it marks `web: false`, for office programs. |
| `css/fonts.css` | MUST if the brand ships web fonts | One `@font-face` rule per font of `json/fonts.json`, with its `unicode-range` if it has one, its `src` relative to the file, so web products link it next to `css/tokens.css` instead of falling back silently. |
| `brand/RIGHTS.md` | MUST if the brand ships web fonts | The brand release's `RIGHTS.md`, so the terms of redistribution travel with the copied files. |
| `LICENSES/`, `REUSE.toml` | MUST | The text of the design system's licence, of the brand's licence (if `brand/RIGHTS.md` is copied) and of every copied font's licence in `LICENSES/<licence>.txt`, and a [REUSE 3.3][reuse] `REUSE.toml` that gives the release's own files the design system's licence and copyright, each copied font file and its licence text the font's own copyright and licence, and `brand/RIGHTS.md` the brand's, all read from the brand release's manifest, so a vendored release is REUSE-compliant on its own. |
| `catalog/index.html` | SHOULD | Every colour role in every mode, the contrast matrix and a type specimen. |

These are the outputs of this version, each built by the reference tool; how a further one, such
as a React wrapper or a native platform, would be added is said under
[extension model](README.md#extension-model).

Breakpoints are data (JSON, TypeScript), not CSS variables, because media queries cannot
read variables. Platform differences go through the `platform` modifier, not through new roles.

## Configuration

<!-- validate: config.schema.json -->
```json
{
  "release": "example-co/design-system",
  "name": "Example Co design system",
  "licence": "LicenseRef-Example-Co",
  "copyright": "2026 Example Co",
  "placement": "separate",
  "brand": "external/brand/",
  "resolver": "src/example.resolver.json",
  "contrast": {
    "level": "AA",
    "pairs": [
      { "foreground": "content.default", "background": "surface.default", "minimum": 7 },
      { "foreground": "action.text", "background": "surface.default" },
      { "foreground": "border.input", "background": "surface.default", "kind": "non-text" }
    ]
  },
  "outputs": ["json", "contrast", "css", "ts", "catalog"]
}
```

- `release` is the release name `<owner>/<repository>` used in the manifest; `name` the display
  name, by default the release name; `cssPrefix` the [prefix of the CSS
  variables](products.md#the-prefix), by default `ds`.
- `placement` is `separate` (default) or `embedded` ([placement](#placement)).
- `licence` is the licence of the release, one SPDX licence identifier or `LicenseRef-…` (no
  expression); its text is `LICENSES/<licence>.txt` of the design system's repository (the
  product's root for an embedded design system). `copyright` is the release's
  `SPDX-FileCopyrightText`, one non-blank line such as `2026 Example Co` or a list of such lines
  for several holders; the copyrights of the brand and of its fonts take the same form, and
  `REUSE.toml` names every holder. Fonts keep the licence the brand gives them.
- Paths (`brand`, `resolver`, `out`) are relative to `design-system.json`, and `resolver` and `out`
  stay in the repository; the release version is
  the semantic version in the `VERSION` file next to it, the only version source of the release.
- `out` is the folder the release is built into, by default `dist/` (separate) or the product's
  `dist/design-system/` (embedded). A product whose `dist/` is ignored build output, as in many
  JavaScript repositories, sets another folder, such as `"out": "dist/"` for `design/dist/`, and
  keeps it in Git ([placement](#placement)).
- `systemSettings` lets own contexts follow a system setting (see [modes](modes.md)).
- A contrast pair's `kind` sets the ratio (see [checks](checks.md)); `over` names the opaque token a
  translucent background is composited over (default `surface.default`); `minimum` is an own
  minimum ratio of the pair, such as 7 for body text, never below the level's minimum for its
  kind.
- `outputs` lists what the build writes, from `json`, `contrast`, `css`, `ts` and `catalog`;
  `json` and `contrast` are always required, and `css` or `ts` is the platform output.
  `json/fonts.json`, `css/fonts.css` and `brand/RIGHTS.md` are not configured: they are written
  whenever the brand release ships font files.
  An output the pipeline cannot build is an error, never silently skipped.

## Tools

A tool for design systems offers the commands of the shared [tooling contract][tooling]: `init`
writes a design system on a vendored brand release that `check` and `build` pass at once, `check`
verifies the vendored base against its manifest and runs every check of [checks](checks.md), and
`build` runs them and writes the release with `manifest.json` and `SHA256SUMS`, by default into
`dist/` next to `design-system.json` (separate) or `dist/design-system/` of the product
(embedded). A build never replaces a folder that is, contains or lies inside the sources, the brand
release or the base.

The reference tool is `tools/ds.py` of the base release, with Terrazzo pinned in
`package.json` and `package-lock.json`; its command lines, options and behaviour are in
[its documentation](../docs/reference-tool.md).

[tooling]: ../external/common/spec/tooling.md

## Placement

A design system is placed in one of two ways:

- **Separate:** a repository `design-system` of its own that vendors the brand release and is
  consumed by products; its files live in `src/` and `design-system.json` at the root.
- **Embedded:** inside the one product that uses it, in `design/design-system.json`
  (`"placement": "embedded"`), `design/<name>.resolver.json` and its token files such as
  `design/semantic.tokens.json`, next to an embedded brand in `design/brand/`; built with the same
  tooling and the same checks. The embedded brand and design system take their version from the
  one file `design/VERSION`, with its entry in `design/CHANGELOG.md`, never from a version of the
  product. The embedded brand is built first into the product's `dist/brand/`; the design system
  reads that built release (`"brand": "../dist/brand/"`, verified against its manifest like a
  vendored one) and is built into the product's `dist/design-system/`. Its licence text lives in
  the product's `LICENSES/`. A brand that several products share stays separate and is vendored,
  for example in `external/brand/`; an embedded design system then reads it there
  (`"brand": "../external/brand/"`) and keeps `design/VERSION` for itself.

A design system moves from embedded to separate when a second product needs it.
