# Modes

Modes MUST be modelled as modifiers of a [DTCG resolver][resolver] file
(`<name>.resolver.json`); every modifier MUST name a `default` context.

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
files of vendored brand releases that match their manifests. `color.palette`, `color.context`
and `color.role` come only from brand releases; no other set or modifier declares them, so
nothing overrides a verified brand. The `resolutionOrder` refers only to named sets and
modifiers, and every source is inline tokens or a plain relative path to a JSON file (no scheme,
fragment, query, percent escape or symbolic link), so tooling reads exactly what the converter
reads, offline. These rules keep a design system consistent with its brand; they are no defence
against the design system's own authors.

```json
{
  "name": "Example Co design system",
  "version": "2025.10",
  "sets": {
    "brand": { "sources": [{ "$ref": "../external/brand/tokens/tokens.json" }] },
    "primitive": { "sources": [{ "$ref": "primitive.json" }] },
    "semantic": { "sources": [{ "$ref": "semantic.json" }] }
  },
  "modifiers": {
    "colorScheme": {
      "contexts": { "light": [{ "$ref": "modes/light.json" }], "dark": [{ "$ref": "modes/dark.json" }] },
      "default": "light"
    },
    "contrast": {
      "contexts": { "standard": [], "high": [{ "$ref": "modes/high.json" }] },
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

Note (reference pipeline): `tools/ds.py` writes its rules with `:where()`, so they carry no
specificity and a product's own `:root` overrides win. Its selectors resolve the nearest ancestor
exactly for up to two nested values of the same modifier; inside a third alternating level (light
in dark in light), an element that sets only another modifier keeps the values it inherits. It
sets the CSS `color-scheme` only for the contexts `light` and `dark`.

## Accent overrides

A product MAY change the accent per tenant or instance. It MUST override only `action.default`,
`action.hover`, `action.subtle`, `action.text`, `content.on-action` and `border.focus`, and each
override MUST pass the contrast rules, either checked at build time for a curated set or at
runtime with the contrast function the design system ships.
