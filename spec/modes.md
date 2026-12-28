# Modes

The terms follow the DTCG resolver module and the [glossary][glossary]:

- A **modifier** is one dimension in which token values vary, such as `colorScheme`.
- A **context** is one value of a modifier, such as `dark`. A **mode** is the everyday word for a
  context ("dark mode"); the specification says context where it means the resolver's.
- A **permutation** is one context chosen for every modifier: `colorScheme` with `light` and
  `dark` and `contrast` with `standard` and `high` give four permutations.
- A **brand context** of brand-base (`color.context.light`, the background a brand is shown on) is
  not a modifier context; the contexts `light` and `dark` of `colorScheme` read the brand contexts
  of the same name. A **surface** is a background token of this vocabulary (`surface.raised`),
  while brand-base names by surface the background an artwork is drawn for.

Modes MUST be modelled as modifiers of a [DTCG resolver][resolver] file
(`<name>.resolver.json`); every modifier MUST name a `default` context.

[glossary]: ../external/common/spec/glossary.md

[resolver]: https://www.designtokens.org/tr/2025.10/resolver/

The resolver MUST have a set named `semantic`. Tokens declared in that set, and tokens declared
in a modifier context that no other set declares, form the semantic tier; every other set (the
vendored brand release, primitives) is the primitive tier, which only feeds references and never
appears in an output. A modifier context that overrides primitive tokens stays primitive.

Brand tokens are always primitive: every token under `color` (the brand release's
`color.palette`, `color.context` and `color.role`, and a design system's own colour primitives)
belongs to the primitive tier wherever it is declared, also in the set `semantic` or a modifier
context. It is not checked against the [vocabulary](vocabulary.md), need not exist in every
permutation and never appears in an output. So a `brand` modifier can switch to a brand whose
palette has other colours. With a `brand` modifier, every brand is one of its contexts, the
default context reads the brand release named in the configuration, and there is no set `brand`
(it would silently fill names a brand lacks from the default brand); its contexts MUST read only
files of brand releases in the repository (vendored, or built into the product's `dist/brand/`
for an embedded design system) that match their manifests. `color.palette`, `color.context`
and `color.role` come only from brand releases; no other set or modifier declares them, so
nothing overrides a verified brand. The `resolutionOrder` refers only to named sets and
modifiers, and every source is inline tokens or a plain relative path to a JSON file (no scheme,
fragment, query, percent escape or symbolic link), so tooling reads exactly what the converter
reads, offline. Token files SHOULD be named `<name>.tokens.json`, as the DTCG format recommends;
a plain `.json` file is accepted too. These rules keep a design system consistent with its brand;
they are no defence against the design system's own authors.

```json
{
  "name": "Example Co design system",
  "version": "2025.10",
  "sets": {
    "brand": { "sources": [{ "$ref": "../external/brand/tokens/tokens.json" }] },
    "primitive": { "sources": [{ "$ref": "primitive.tokens.json" }] },
    "semantic": { "sources": [{ "$ref": "semantic.tokens.json" }] }
  },
  "modifiers": {
    "colorScheme": {
      "contexts": { "light": [{ "$ref": "modes/light.tokens.json" }], "dark": [{ "$ref": "modes/dark.tokens.json" }] },
      "default": "light"
    },
    "contrast": {
      "contexts": { "standard": [], "high": [{ "$ref": "modes/high.tokens.json" }] },
      "default": "standard"
    }
  },
  "resolutionOrder": [
    { "$ref": "#/sets/brand" }, { "$ref": "#/sets/primitive" }, { "$ref": "#/sets/semantic" },
    { "$ref": "#/modifiers/colorScheme" }, { "$ref": "#/modifiers/contrast" }
  ]
}
```

## Reserved modifier names

| Modifier | Contexts | Use |
| --- | --- | --- |
| `colorScheme` | `light`, `dark` | Colour scheme. |
| `contrast` | `standard`, `high` | Higher contrast on request of the user or system. |
| `motion` | `full`, `reduced` | Reduced motion sets durations to zero. |
| `density` | `comfortable`, `compact` | Denser layouts for tools. |
| `brand` | brand slugs | Several brands in one design system. |
| `platform` | `web`, `touch`, `native` … | Platform differences such as larger radii on touch. |

Own modifiers MUST start with `x-`. A reserved modifier uses the contexts of this table (any for
`brand` and `platform`) and MAY add own contexts starting with `x-`. Every combination of contexts
is a permutation; tooling MUST check contrast in every permutation, not only in the default.

## Switching and nesting

Web outputs MUST let every modifier be chosen by an attribute on any element (`data-theme` for
`colorScheme`, `data-<modifier>` in kebab-case for the others), so a dark section inside a light
page works. An element takes each modifier from its own attribute, else from the nearest ancestor
that sets it. `colorScheme`, `contrast` and `motion` MUST also follow the system setting when
neither the element nor an ancestor sets the attribute:

| Modifier | System setting | Context |
| --- | --- | --- |
| `colorScheme` | `prefers-color-scheme: light` or `dark` | `light` or `dark` |
| `contrast` | `prefers-contrast: more` | `high` |
| `motion` | `prefers-reduced-motion: reduce` | `reduced` |

Without an attribute or a matching setting, the modifier's default context applies.

A design system MAY let an own modifier's context, an own context of a reserved modifier, or a
context of `platform` follow a further system setting: `systemSettings` in `design-system.json`
maps it to a media condition, for example `(prefers-reduced-transparency: reduce)` for a context
`reduced` of an own modifier `x-transparency`, `(prefers-contrast: less)` for an own context
`x-less` of `contrast`, or `(pointer: coarse) or (width < 40rem)` for `touch` of `platform`, so
larger targets follow a coarse pointer or a small window on the web. A condition is one media
feature, or several joined by `and` or by `or`. It never replaces a setting of the table above and
never names a default context, and a condition switches only one context: neither the table nor
another own setting may already use it. Where the conditions of two contexts of one modifier hold
at once, the context that comes later in the resolver wins.

<!-- validate: config.schema.json -->
```json
{
  "release": "example-co/design-system",
  "licence": "LicenseRef-Example-Co",
  "copyright": "2026 Example Co",
  "resolver": "src/example.resolver.json",
  "contrast": { "pairs": [{ "foreground": "content.default", "background": "surface.default" }] },
  "systemSettings": {
    "x-transparency": { "reduced": "(prefers-reduced-transparency: reduce)" },
    "contrast": { "x-less": "(prefers-contrast: less)" },
    "platform": { "touch": "(pointer: coarse) or (width < 40rem)" }
  },
  "outputs": ["json", "contrast", "css"]
}
```

How the reference tool writes these selectors, and its limits with nested modes, is in
[its documentation](../docs/reference-tool.md#-css).

## High contrast per colour scheme

`contrast` and `colorScheme` combine without an own system setting: `high` applies in both schemes.
Where it needs other values in dark than in light, each scheme declares them as primitives under one
name, and `high` refers to that name. The values then follow the system settings and the attributes
alike; a condition such as `(prefers-contrast: more) and (prefers-color-scheme: dark)` would miss a
`data-theme` that the page sets.

```json
{
  "modifiers": {
    "colorScheme": {
      "contexts": {
        "light": [{ "color": { "high": { "$type": "color", "line": { "$value": "{color.gray.900}" } } } }],
        "dark": [{ "color": { "high": { "$type": "color", "line": { "$value": "{color.gray.50}" } } } }]
      },
      "default": "light"
    },
    "contrast": {
      "contexts": {
        "standard": [],
        "high": [{ "border": { "$type": "color", "default": { "$value": "{color.high.line}" } } }]
      },
      "default": "standard"
    }
  }
}
```

The contexts hold their tokens inline here to be short; files work the same way.

## Accent overrides

A product MAY change the accent per tenant or instance. It MUST override only `action.default`,
`action.hover`, `action.subtle`, `action.text`, `content.on-action` and `border.focus`, and each
override MUST pass the contrast rules, either checked at build time for a curated set or at
runtime with the contrast ratio of
[WCAG 2.2](https://www.w3.org/TR/WCAG22/#dfn-contrast-ratio), which the product computes itself.
