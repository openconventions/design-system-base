# Modes

Modes MUST be modelled as modifiers of a [DTCG resolver][resolver] file
(`<name>.resolver.json`), with a `default` context.

[resolver]: https://www.designtokens.org/tr/2025.10/resolver/

## Reserved modifier names

| Modifier | Contexts | Use |
| --- | --- | --- |
| `colorScheme` | `light`, `dark` | Colour scheme. |
| `contrast` | `standard`, `high` | Higher contrast on request of the user or system. |
| `motion` | `full`, `reduced` | Reduced motion sets durations to zero. |
| `density` | `comfortable`, `compact` | Denser layouts for tools. |
| `brand` | brand slugs | Several brands in one design system. |
| `platform` | `web`, `touch`, `native` … | Platform differences such as larger radii on touch. |

Own modifiers MUST start with `x-`. Every combination of contexts is a
permutation; tooling MUST check contrast in every permutation, not only in the default.

## Switching and nesting

Web outputs MUST let every modifier be chosen by an attribute on any element (`data-theme` for
`colorScheme`, `data-<modifier>` for the others), so a dark section inside a light page works.
`colorScheme`, `contrast` and `motion` MUST also follow the system setting
(`prefers-color-scheme`, `prefers-contrast`, `prefers-reduced-motion`) when no attribute is set.

## Accent overrides

A product MAY change the accent per tenant or instance. It MUST override only `action.default`,
`action.hover`, `action.subtle`, `action.text`, `content.on-action` and `border.focus`, and each
override MUST pass the contrast rules, either checked at build time for a curated set or at
runtime with the contrast function the design system ships.
