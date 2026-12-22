# 🧩 Translation to other systems

Names of widely used systems and the tokens of [vocabulary v1](../spec/vocabulary.md) that mean
the same, for a design system that moves from one of them or a product that keeps its framework's
names on top of the release. The tables are a starting point, not a mapping a tool applies: the
same name means different things in different systems, and a product checks what it uses a name
for. The values stay the organisation's.

A name of this kind belongs on the product's side, pointing at the release, such as
`--primary: var(--ds-action-default)`; the release itself keeps the vocabulary.

## 🧩 shadcn/ui

The CSS variables of [shadcn/ui](https://ui.shadcn.com/docs/theming), each with a
`-foreground` partner for what sits on it.

| shadcn/ui | Vocabulary v1 | Note |
| --- | --- | --- |
| `--background`, `--foreground` | `surface.default`, `content.default` | |
| `--card`, `--card-foreground` | `surface.raised`, `content.default` | |
| `--popover`, `--popover-foreground` | `surface.overlay`, `content.default` | |
| `--primary`, `--primary-foreground` | `action.default`, `content.on-action` | `brand.default` where it is the identity colour, not a control |
| `--secondary`, `--secondary-foreground` | `neutral.subtle`, `content.default` | a quiet button or badge |
| `--muted`, `--muted-foreground` | `surface.sunken`, `content.muted` | |
| `--accent`, `--accent-foreground` | `surface.default.hover`, `content.default` | the hover and highlight of items in menus and lists; `action.subtle` where it marks a selection in the action colour |
| `--destructive` | `danger.default` (fill), `danger.text` (text) | `content.on-danger` on the fill |
| `--border` | `border.default` | |
| `--input` | `border.input` | 3 : 1 against the surface |
| `--ring` | `border.focus` | with `focus.width` and `focus.offset` |
| `--chart-1` … `--chart-5` | `data.categorical.1` … `data.categorical.5` | |
| `--sidebar-*` | the same roles under an own `x-` role, or the plain roles | |
| `--radius` | `radius.control` | shadcn/ui derives the others from it; give `radius.item`, `radius.panel` and `radius.overlay` their own values |

## 🧩 Material 3

The colour roles of [Material Design 3](https://m3.material.io/styles/color/roles), written as
in its CSS custom properties (`--md-sys-color-<role>`).

| Material 3 | Vocabulary v1 | Note |
| --- | --- | --- |
| `primary`, `on-primary` | `action.default`, `content.on-action` | |
| `primary-container`, `on-primary-container` | `action.subtle`, `action.subtle.text` | a selected or tonal control |
| `secondary`, `tertiary` and their containers | `neutral.*`, or an own `x-` intent | Material's secondary and tertiary are hues, not levels |
| `error`, `on-error`, `error-container` | `danger.default`, `content.on-danger`, `danger.subtle` | |
| `surface`, `on-surface` | `surface.default`, `content.default` | |
| `on-surface-variant` | `content.muted` | |
| `surface-container-lowest` … `surface-container-highest` | `surface.canvas`, `surface.sunken`, `surface.default`, `surface.raised`, `surface.overlay` | by use, not by the order of the steps |
| `surface-dim`, `surface-bright` | own `x-` variants of `surface.default` | |
| `inverse-surface`, `inverse-on-surface` | `surface.inverse`, `content.inverse` | |
| `outline`, `outline-variant` | `border.strong` or `border.input`, `border.default` | |
| `scrim`, `shadow` | `surface.scrim`, `shadow.color` | |
| shape `corner-*` | `radius.item`, `radius.control`, `radius.panel`, `radius.overlay`, `radius.full` | by use |
| motion `duration-*`, `easing-*` | `duration.*`, `easing.standard`, `easing.emphasized` | |

## 🧩 Tailwind CSS

[Tailwind CSS v4](https://tailwindcss.com/docs/theme) has theme namespaces, not roles; a product
points them at the release ([products](../spec/products.md#tailwind-css-v4)).

| Tailwind namespace | Vocabulary v1 |
| --- | --- |
| `--color-*` | the colour roles, such as `--color-surface: var(--ds-surface-default)` |
| `--spacing` | `space.1` (with a linear scale), else `--spacing-<n>` per step of `space.<n>` |
| `--radius-*` | `radius.*` |
| `--shadow-*` | `shadow.raised`, `shadow.overlay`, `shadow.dialog` |
| `--text-*`, `--font-*`, `--font-weight-*` | `text.*`, `font.body`, `font.mono`, `font.weight.*` |
| `--ease-*`, `--animate-*` | `easing.*`, `duration.*` |
| `--breakpoint-*` | `breakpoint.*`, which the release gives as data |

The default palette of Tailwind (`slate-500`, `blue-600` …) are primitives: they belong to the
brand's palette or the design system's `color` primitives, never to a product's classes.

## 🎨 Radix Colors

The twelve steps of a [Radix Colors](https://www.radix-ui.com/colors/docs/palette-composition/understanding-the-scale)
scale have a use each; they map to roles of the intent (or of `neutral` for the grey scale).

| Radix step | Use in Radix | Vocabulary v1 |
| --- | --- | --- |
| 1, 2 | app background, subtle background | `surface.canvas`, `surface.default`, `surface.sunken` |
| 3, 4, 5 | element background: normal, hover, pressed or selected | `<intent>.subtle`, `<intent>.subtle.hover`, `<intent>.subtle.pressed` or `.selected` |
| 6, 7, 8 | borders: subtle, element and focus, hover | `border.subtle`, `border.default` and `border.focus`, `border.strong` |
| 9, 10 | solid background, its hover | `<intent>.default`, `<intent>.hover` |
| 11, 12 | text: low and high contrast | `<intent>.text`, `content.default` |

## 💡 Selected

Systems use one word for two things. A selected item in the action colour, such as a chosen tab or
a selected chip, is `action.subtle` with `action.subtle.text`; a selected row or item in a neutral
list is the state `selected` of its surface, such as `surface.default.selected`. Neither is an
intent of its own.
