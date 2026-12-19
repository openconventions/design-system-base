# Outputs

A design-system release follows the [release contract][releases] of the handbook base. Its outputs
live in `dist/<platform>/` and are listed in the manifest.

[releases]: https://github.com/openconventions/handbook-base/blob/main/spec/releases.md

| Output | Level | Content |
| --- | --- | --- |
| `json/tokens.json` | MUST | The semantic tokens of every permutation, aliases resolved, with the modifiers and their contexts. |
| `json/contrast.json` | MUST | Every checked pair with its ratio per permutation. |
| at least one platform output | MUST | One of the outputs below, for the platforms the products use. |
| `css/tokens.css` | MUST for web products | CSS variables of the semantic tokens with the prefix `--ds-` (configurable), every mode switchable as in [modes](modes.md). |
| flat values | MUST for platforms without modes (React Native, e-mail, PDF, canvas) | Values per permutation: numbers without units (px, with `rem` at 16 px; ms), absolute line heights, one font family per weight, hex colours with their alpha (`#rrggbbaa` when translucent, also in borders, shadows and gradient stops), easings as Bézier tuples. A platform that needs opaque colours (e-mail) composites translucent ones over `surface.default` itself. The reference implementation writes `ts/tokens.ts`. |
| `json/fonts.json` | MUST if the brand ships font files | Family, weight, style, file, SHA-256 and licence of every shipped font, read from the `fonts` of the brand release's manifest; the files and their licence texts are copied to the same paths in this release. Fonts the brand may not redistribute have no file and are not listed. |
| `css/fonts.css` | MUST if the brand ships font files | One `@font-face` rule per shipped font, its `src` relative to the file, so web products link it next to `css/tokens.css` instead of falling back silently. |
| `brand/RIGHTS.md` | MUST if the brand ships font files | The brand release's `RIGHTS.md`, so the terms of redistribution travel with the copied files. |
| `catalog/index.html` | SHOULD | Every role in every mode, the contrast matrix, a type specimen, the interaction contracts. |
| `tailwind/theme.css` | MAY | Tailwind v4 theme with the default palette switched off. |
| `adapters/shadcn.css` | MAY | shadcn variables mapped to `--ds-*`. |
| `swift/`, `compose/`, `android/`, `flutter/` | MAY | Native outputs. |
| `icons/`, `react/` | MAY | The organisation's icons in `currentColor`, the brand mark, status symbols; an optional React wrapper. |

Breakpoints are data (JSON, TypeScript, Tailwind), not CSS variables, because media queries cannot
read variables. Platform differences go through the `platform` modifier, not through new roles.

## Configuration

<!-- validate: config.schema.json -->
```json
{
  "name": "example-co/design-system",
  "title": "Example Co design system",
  "profile": "separate",
  "brand": "external/brand/",
  "resolver": "src/example.resolver.json",
  "contrast": {
    "level": "AA",
    "pairs": [
      { "foreground": "content.default", "background": "surface.default" },
      { "foreground": "action.text", "background": "surface.default" },
      { "foreground": "border.input", "background": "surface.default", "kind": "non-text" }
    ]
  },
  "outputs": ["json", "contrast", "css", "ts", "catalog"]
}
```

- `name` is the release name `<owner>/<repository>` used in the manifest; `title` the display
  name.
- Paths (`brand`, `resolver`) are relative to `design-system.json`; the release version is the
  semantic version in the `VERSION` file next to it.
- A pair's `kind` sets the ratio (see [checks](checks.md)); `over` names the opaque token a
  translucent background is composited over (default `surface.default`).
- `outputs` lists what the build writes; `json` and `contrast` are always required.
  `json/fonts.json`, `css/fonts.css` and `brand/RIGHTS.md` are not configured: they are written
  whenever the brand release ships font files.
  An output the pipeline cannot build is an error, never silently skipped.

## Reference pipeline

The base release ships `tools/ds.py` (Python 3 with `jsonschema`) and pins Terrazzo in
`package.json` and `package-lock.json`. `ds.py install` copies those two files into `.ds-tools/`
of the design system and runs `npm ci --ignore-scripts` (Node.js) there, so neither the vendored
base nor a product's own `package.json` is touched. `.ds-tools/` is git-ignored (`install` writes
a `.gitignore` into it). `ds.py` uses the Terrazzo next to the base or in `.ds-tools/`, never one
further up, and refuses a `.ds-tools/` whose package files differ from the base's or whose
Terrazzo packages have other versions than the pinned ones.

```sh
python3 external/design-system-base/tools/ds.py install .
python3 external/design-system-base/tools/ds.py check .
python3 external/design-system-base/tools/ds.py build . --out dist
python3 external/design-system-base/tools/ds.py build . --out dist --check
```

`install` is the only step that needs network. `check` verifies the vendored base against its
manifest and runs every check of [checks](checks.md); `build` runs them and writes `dist/` with
`manifest.json` and `SHA256SUMS`; `--check` rebuilds in a temporary folder and fails if `dist/`
differs. `build` replaces only a missing or empty folder or an earlier release of the same name,
and never one that is, contains or lies inside the sources, the brand release or the base.

## Profiles

- **Separate:** a repository `design-system` of its own that vendors the brand release and is
  consumed by products; its files live in `src/` and `design-system.json` at the root.
- **Embedded:** inside the one product that uses it, in `design/tokens.json`,
  `design/<name>.resolver.json` and `design/design-system.json`, next to an embedded brand in
  `design/brand/`; built with the same tooling and the same checks.

A design system moves from embedded to separate when a second product needs it.
