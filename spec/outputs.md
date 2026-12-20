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
| flat values | MUST for platforms without modes (React Native, e-mail, PDF, canvas) | Values per permutation: numbers without units (px, with `rem` at 16 px; ms), absolute line heights, one font family per weight, hex colours with their alpha (`#rrggbbaa` when translucent, also in borders, shadows and gradient stops), easings as Bézier tuples. A platform that needs opaque colours (e-mail) composites translucent ones over `surface.default` itself. The reference implementation writes `ts/tokens.ts`. |
| `json/fonts.json` | MUST if the brand ships font files | Family, weight, style, file, SHA-256, licence and copyright of every shipped font, read from the `fonts` of the brand release's manifest, with the brand's `licence` and `copyright`; the files and their licence texts are copied to the same paths in this release. Fonts the brand may not redistribute have no file and are not listed. |
| `css/fonts.css` | MUST if the brand ships font files | One `@font-face` rule per shipped font, its `src` relative to the file, so web products link it next to `css/tokens.css` instead of falling back silently. |
| `brand/RIGHTS.md` | MUST if the brand ships font files | The brand release's `RIGHTS.md`, so the terms of redistribution travel with the copied files. |
| `LICENSES/`, `REUSE.toml` | MUST | The text of the design system's licence, of the brand's licence (if `brand/RIGHTS.md` is copied) and of every shipped font's licence in `LICENSES/<licence>.txt`, and a [REUSE 3.3][reuse] `REUSE.toml` that gives the release's own files the design system's licence and copyright, each copied font file and its licence text the font's own copyright and licence, and `brand/RIGHTS.md` the brand's, all read from the brand release's manifest, so a vendored release is REUSE-compliant on its own. |
| `catalog/index.html` | SHOULD | Every role in every mode, the contrast matrix, a type specimen, the interaction contracts. |
| `tailwind/theme.css` | MAY | Tailwind v4 theme with the default palette switched off. |
| `adapters/shadcn.css` | MAY | shadcn variables mapped to `--ds-*`. |
| `swift/`, `compose/`, `android/`, `flutter/` | MAY | Native outputs. |
| `icons/` | MAY | The organisation's icons in `currentColor`, the brand mark, status symbols. |

The MAY outputs are frozen; where a further one, such as a React wrapper, could come later is
said under [extension points](README.md#extension-points).

Breakpoints are data (JSON, TypeScript, Tailwind), not CSS variables, because media queries cannot
read variables. Platform differences go through the `platform` modifier, not through new roles.

## Configuration

<!-- validate: config.schema.json -->
```json
{
  "name": "example-co/design-system",
  "title": "Example Co design system",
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

- `name` is the release name `<owner>/<repository>` used in the manifest; `title` the display
  name.
- `placement` is `separate` (default) or `embedded` ([placement](#placement)). Its old name
  `profile` is still read, with a warning to rename it; both at once are an error.
- `licence` is the licence of the release, one SPDX licence identifier or `LicenseRef-…` (no
  expression); its text is `LICENSES/<licence>.txt` of the design system's repository (the
  product's root for an embedded design system). `copyright` is the release's
  `SPDX-FileCopyrightText`, one non-blank line such as `2026 Example Co` or a list of such lines
  for several holders; the copyrights of the brand and of its fonts take the same form, and
  `REUSE.toml` names every holder. Fonts keep the licence the brand gives them.
- Paths (`brand`, `resolver`) are relative to `design-system.json`; the release version is the
  semantic version in the `VERSION` file next to it, the only version source of the release.
- `systemSettings` lets own contexts follow a system setting (see [modes](modes.md)).
- A contrast pair's `kind` sets the ratio (see [checks](checks.md)); `over` names the opaque token a
  translucent background is composited over (default `surface.default`); `minimum` is an own
  minimum ratio of the pair, such as 7 for body text, never below the level's minimum for its
  kind.
- `outputs` lists what the build writes; `json` and `contrast` are always required.
  `json/fonts.json`, `css/fonts.css` and `brand/RIGHTS.md` are not configured: they are written
  whenever the brand release ships font files.
  An output the pipeline cannot build is an error, never silently skipped.

## Reference pipeline

The base release ships `tools/ds.py` (Python 3.11 or later with `jsonschema` 4.18 or later) and
pins Terrazzo in `package.json` and `package-lock.json`, which needs Node.js 20.12 or later.
`ds.py install` copies those two files into `.ds-tools/` of the design system and runs
`npm ci --ignore-scripts` there, so neither the vendored base nor a product's own `package.json`
is touched. `.ds-tools/` is git-ignored (`install` writes
a `.gitignore` into it). `ds.py` uses the Terrazzo next to the base or in `.ds-tools/`, never one
further up, and refuses a `.ds-tools/` whose package files differ from the base's or whose
Terrazzo packages have other versions than the pinned ones.

```sh
python3 external/design-system-base/tools/ds.py init . --licence LicenseRef-Example-Co \
  --copyright "2026 Example Co"
python3 external/design-system-base/tools/ds.py install .
python3 external/design-system-base/tools/ds.py check .
python3 external/design-system-base/tools/ds.py build .
python3 external/design-system-base/tools/ds.py build . --check
python3 external/design-system-base/tools/ds.py build . --since ../previous-dist
python3 external/design-system-base/tools/ds.py build . --since names.json
```

`init` writes a minimal design system with the given `--licence` and `--copyright` on the
vendored brand release (`--brand`, by default `external/brand/`, or `../dist/brand/` with
`--embedded`) that `check` and `build` pass at once:
the configuration, `VERSION`, a resolver with the sets `brand`, `primitive` and `semantic` and
the modifier `colorScheme`, semantic tokens in `.tokens.json` files with the
[required contents](contents.md#what-the-check-verifies) and their contrast pairs (the colours
read from the brand's roles, starter values for the rest, and starter colours of the intents
computed to reach 4.5 : 1 on the brand's backgrounds, each marked for the organisation to
change), `CHANGELOG.md` with an entry for `VERSION`, `extensions.md`, the licence texts in
`LICENSES/` (a placeholder for a text it does not ship, which `check` warns about), `REUSE.toml`,
`.gitignore`, `.gitattributes` (`* text=auto eol=lf`) and a section "Commands" in `AGENTS.md`
(written, or appended to one without it). It never replaces a file and refuses a folder that
holds more than `external/` (and, embedded, `brand/`, `VERSION` and `CHANGELOG.md`) unless
`--force` adds the missing files only.

`install` is the only step that needs network. `check` verifies the vendored base against its
manifest and runs every check of [checks](checks.md); `build` runs them and writes the release
with `manifest.json` and `SHA256SUMS` into `--out`, by default into `dist/` next to
`design-system.json` (separate) or `dist/design-system/` of the product (embedded); `--check`
rebuilds in a temporary folder and fails if that folder differs, and `--since` compares with a
previous release, a name map of a first migration or both ([versions](checks.md#versions)).
`build` replaces only a missing or empty folder or an earlier release of the same name, and never
one that is, contains or lies inside the sources, the brand release or the base.

Every command prints its findings as text lines for people (`<level>: <where>: <message>` and an
indented `hint:`), or with `--json` as one JSON object, with the exit codes of the shared
[tooling contract][tooling]; the release ships the findings schema in
`schemas/common/v1/`. Files are written with LF line endings and the output is UTF-8 on
every platform; `ds.py` finds `npm` and `node` on `PATH` (also `npm.cmd` on Windows) and passes
file URLs to Terrazzo.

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
  for example in `external/brand/`.

A design system moves from embedded to separate when a second product needs it.
