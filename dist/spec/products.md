# Products

This page is informative: it shows front-end developers how a product uses a design-system
release built with this base. The rules are in [vocabulary](vocabulary.md), [modes](modes.md)
and [outputs](outputs.md).

## Token names

A token name takes one of two forms ([grammar](vocabulary.md#grammar)):

- `<category>.<role>[.<variant>][.<state>]`, such as `surface.raised` or `border.input.hover`;
- `<intent>[.<emphasis>][.<variant>][.<state>]`, such as `action.default`, `danger.text` or
  `action.subtle.text.pressed`.

On the web, a token is the CSS variable `--<prefix>-<name with hyphens>`: `action.default` is
`--ds-action-default`. In `ts/tokens.ts` it is camelCase, such as `actionDefault` in the result
of `tokens({ colorScheme: "dark" })`.

## From the brand to the design system

The brand release (brand-base) has a background and five roles per brand context; the design
system turns them into semantic tokens. `ds.py init` starts with this mapping; a design system may
map more tokens to the same brand roles.

| Brand release | Design-system tokens |
| --- | --- |
| `color.context.<context>.background` | `surface.default` |
| `color.role.<context>.text` | `content.default` |
| `color.role.<context>.brand` | `brand.default`, `action.default` |
| `color.role.<context>.on-brand` | `content.on-brand`, `content.on-action` |
| `color.role.<context>.brand-text` | `brand.text`, `action.text` |
| `color.role.<context>.focus` | `border.focus` |

`<context>` is `light`, and `dark` if the brand has one; the contexts of the modifier
`colorScheme` read the brand contexts of the same name. Products use the design system's
variables, not the brand's `--<cssPrefix>-…` variables of `tokens/brand.css`.

## Using the tokens on a page

```html
<link rel="stylesheet" href="design-system/css/fonts.css">
<link rel="stylesheet" href="design-system/css/tokens.css">
<body style="background: var(--ds-surface-default); color: var(--ds-content-default)">
  <section data-theme="dark">…</section>
  <button style="background: var(--ds-action-default); color: var(--ds-content-on-action)">Save</button>
```

Without an attribute, the page follows the system setting (`prefers-color-scheme`); `data-theme`
chooses the colour scheme on any element and its descendants, and the other modifiers use
`data-<modifier>`, such as `data-contrast="high"`.

## The prefix

Every variable starts with `--ds-`, so the design system's variables never mix with a product's
own custom properties or with the brand's variables. Two design systems on one page each set
their own `prefix.css` in `design-system.json` (`"prefix": { "css": "shop" }` gives
`--shop-action-default`), so their variables do not collide. The mode attributes are shared: a
`data-theme="dark"` switches both design systems.
