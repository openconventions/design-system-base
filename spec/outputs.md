# Outputs

A design-system release follows the [release contract][releases] of the handbook base. Its outputs
live in `dist/<platform>/` and are listed in the manifest.

[releases]: https://github.com/openconventions/handbook-base/blob/main/spec/releases.md

| Output | Level | Content |
| --- | --- | --- |
| `json/tokens.json` | MUST | Resolved tokens per permutation. |
| `json/contrast.json` | MUST | Every checked pair with its ratio per permutation. |
| at least one platform output | MUST | One of the outputs below, for the platforms the products use. |
| `css/tokens.css` | MUST for web products | CSS variables with the prefix `--ds-` (configurable), every mode switchable as in [modes](modes.md). |
| flat values | MUST for platforms without modes (React Native, e-mail, PDF, canvas) | Values per mode: numbers without units, absolute line heights, one font family per weight, opaque colours pre-composited where alpha would be needed, easings as Bézier tuples. The reference implementation writes `ts/tokens.ts`. |
| `json/fonts.json` | MUST if the brand ships fonts | Family, weight and style mapped to the font file of the brand release. |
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
  "name": "Example Co design system",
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

## Profiles

- **Separate:** a repository `design-system` of its own that vendors the brand release and is
  consumed by products; its files live in `src/` and `design-system.json` at the root.
- **Embedded:** inside the one product that uses it, in `design/tokens.json`,
  `design/<name>.resolver.json` and `design/design-system.json`, next to an embedded brand in
  `design/brand/`; built with the same tooling and the same checks.

A design system moves from embedded to separate when a second product needs it.
