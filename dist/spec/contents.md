# Contents

| Level | Content |
| --- | --- |
| Required (MUST) | Source in the DTCG format; tiers `primitive` and `semantic`, products read only `semantic`; an `on-` pair with a contrast rule for every role used as a fill; versioning with `$deprecated` |
| Core (SHOULD; the check warns) | Descriptions on every semantic token; colour roles for surface, content, border, action, brand, the intents `info`, `success`, `warning` and `danger`, and focus; type with families, a role scale, weights and line heights; spacing and sizes including a minimum target size; radii and border widths; focus with colour, width and offset; motion with durations, easings and a rule for reduced motion; at least one mode context; accessibility guidance |
| Recommended (SHOULD) | Light and dark (required for native apps); high contrast and colour-vision variants; a sparse `component` tier (tokens of UI components); elevation, opacity and layers; breakpoints and layout grid for screen products; icon rules including mirroring for right-to-left; content guidelines; a contribution process; generated platform outputs |
| Optional (MAY) | Density as a mode; several brands; dynamic colour; data-visualisation palettes; syntax and skeleton colours; a library of UI components; illustration; print values through `$extensions` |

## What the check verifies

The check gate SHOULD warn about every core content that the tokens and the resolver can show and
that is missing, each with a hint; a group means at least one semantic token in it. A design
system that starts small, or a product that needs only colours, builds without them. A design
system with a web output (`css/tokens.css`) MUST have `surface.default`, `content.default`,
`border.focus` and `focus.width`, and the check fails without them: a product that draws its focus
ring and its page from these variables would lose them silently (WCAG 2.2, 2.4.7 Focus Visible):

| Core content | Tokens or resolver |
| --- | --- |
| Colour roles | `surface.default`, `content.default`, `border.default`, the groups `action.*` and `brand.*` |
| Intents | the groups `info.*`, `success.*`, `warning.*` and `danger.*` |
| Focus | `border.focus`, `focus.width`, `focus.offset` |
| Type | `font.body`; `text.body`, whose typography value carries the weight and line height |
| Spacing and sizes | the group `space.*`; `size.target-min` |
| Radii and border widths | the group `radius.*`; `border.width` |
| Motion | the groups `duration.*` and `easing.*` |
| Mode context | at least one modifier in the resolver |
| Descriptions | a `$description` on every semantic token |

Contrast rules are the configured contrast pairs; which pairs a design system needs, and which the
check only advises, is in [checks](checks.md). Which roles a product uses as fills, the rule for
reduced motion, versioning and the accessibility guidance are documentation that no token shows;
the check does not verify them.

## Interaction contracts instead of UI components

A UI component here is a building block of a product's interface, not a kit component of the
handbook. A design system SHOULD document, for each recurring building block, its anatomy,
variants, states, focus behaviour and status semantics: button, field, dialog and sheet, status
badge, notice, empty state, segmented control and toast. Products implement them with their own
framework.

## Base styles

A design system SHOULD ship base CSS for focus rings, reduced motion, a skip link, visually hidden
text, logical properties (`margin-inline` rather than `margin-left`) and print. Status MUST never
be conveyed by colour alone.
