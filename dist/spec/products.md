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
| `color.role.<context>.focus-on-brand` (if the brand has it) | the colour of a focus ring drawn on `action.default` or `brand.default`, such as an own `border.focus.x-on-action` with a contrast pair (`non-text`) on `action.default` |

`<context>` is `light`, and `dark` if the brand has one; the contexts of the modifier
`colorScheme` read the brand contexts of the same name. Products use the design system's
variables, not the brand's `--<cssPrefix>-…` variables of `tokens/brand.css`.

## Using the tokens on a page

```html
<link rel="stylesheet" href="design-system/css/fonts.css"> <!-- only if the brand ships fonts -->
<link rel="stylesheet" href="design-system/css/tokens.css">
<body style="background: var(--ds-surface-default); color: var(--ds-content-default)">
  <section data-theme="dark">…</section>
  <button style="background: var(--ds-action-default); color: var(--ds-content-on-action)">Save</button>
```

Without an attribute, the page follows the system setting (`prefers-color-scheme`); `data-theme`
chooses the colour scheme on any element and its descendants, and the other modifiers use
`data-<modifier>`, such as `data-contrast="high"`. A product that switches its theme with a class,
as shadcn/ui and Tailwind do with `.dark`, sets `data-theme` on the same element as well;
otherwise a page chosen light under a dark system setting shows dark tokens. A page with only a light
design sets `data-theme="light"` on `<html>` for the same reason, unless neither the design system
nor a brand's `brand.css` on the page has a dark scheme. A print style that sets only
`color-scheme: light` still prints the dark tokens; set `data-theme="light"` while the page prints.

A product that writes its own `@font-face` names the font file by a relative path. Vite leaves a CSS
`url()` that starts with `#`, such as `url("#design-system/fonts/…")`, as it is, and the font is then
missing without an error. After the build, look whether the output holds the font files.

## Focus rings

A focus ring drawn with an offset, `outline: var(--ds-focus-width) solid var(--ds-border-focus)`
with `outline-offset: var(--ds-focus-offset)`, sits on the background next to the control, not on
its fill, so the pair that matters is `border.focus` on `surface.default` (and on every surface it
is shown on), not on `action.default`. A ring drawn on the fill without an offset needs its own
colour with a pair on that fill, which the brand's `focus-on-brand` gives.

## Tailwind CSS v4

Tailwind v4 reads its theme from CSS variables in `@theme`. `@theme inline` points its namespaces
at the design system's variables, so utilities such as `bg-surface`, `rounded-control` and `p-4`
use the release and switch with every mode:

```css
@import "tailwindcss";
@import "./design-system/css/tokens.css";

@custom-variant dark (&:where([data-theme="dark"], [data-theme="dark"] *));

@theme inline {
  --color-surface: var(--ds-surface-default);
  --color-surface-raised: var(--ds-surface-raised);
  --color-content: var(--ds-content-default);
  --color-content-muted: var(--ds-content-muted);
  --color-action: var(--ds-action-default);
  --color-on-action: var(--ds-content-on-action);
  --color-border: var(--ds-border-default);
  --color-danger: var(--ds-danger-default);
  --radius-control: var(--ds-radius-control);
  --radius-panel: var(--ds-radius-panel);
  --shadow-raised: var(--ds-shadow-raised);
  --spacing: var(--ds-space-1);
  --text-body: var(--ds-text-body-font-size);
  --text-body--line-height: var(--ds-text-body-line-height);
  --ease-standard: var(--ds-easing-standard);
}
```

`--spacing` multiplies, so `p-4` is four steps of `space.1`; that holds only for a linear spacing
scale, and a scale with other steps maps them one by one (`--spacing-4: var(--ds-space-4)`). The
names on the left are the product's; the values come only from `--ds-*`.

## A drift test

While a product still keeps copies of values, such as a mail template with fixed colours, a test
compares them with the release (SHOULD, [checks](checks.md)). It reads `json/tokens.json`, the
semantic tokens of every permutation, and fails when a copy differs:

```js
import { readFileSync } from "node:fs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { colors } from "../src/mail/colors.js"; // the product's copies

const release = JSON.parse(readFileSync("external/design-system/json/tokens.json", "utf8"));
const light = release.permutations.find((p) => p.input.colorScheme === "light").tokens;

test("the mail colours follow the design system", () => {
  assert.equal(colors.text, light["content.default"].$value.hex);
  assert.equal(colors.danger, light["danger.text"].$value.hex);
});
```

A product that can import `ts/tokens.ts` uses it instead of copies, and the test becomes
unnecessary.

## The prefix

Every variable starts with `--ds-`, so the design system's variables never mix with a product's
own custom properties or with the brand's variables. Two design systems on one page each set
their own `cssPrefix` in `design-system.json` (`"cssPrefix": "shop"` gives
`--shop-action-default`), so their variables do not collide. The mode attributes are shared: a
`data-theme="dark"` switches both design systems.
