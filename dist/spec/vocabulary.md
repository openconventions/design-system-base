# Vocabulary

## Grammar

Semantic token paths take one of two forms; the spelling per platform (kebab-case, camelCase)
comes from the converter:

- `<category>.<role>[.<variant>][.<state>]` for the groups of the table below, for example
  `surface.default`, `surface.default.hover` or `border.input.hover`;
- `<intent>[.<emphasis>][.<variant>][.<state>]`, with at least one part after the intent, for the
  intents, for example `action.default`, `danger.text`, `action.hover` or
  `action.subtle.text.pressed`.

A **variant** here is a part of a token name, such as `text` in `danger.text`; it is not a
variant of a logo in brand-base. The category `color` is not part of the vocabulary: it holds the
brand's and the design system's colour primitives, which are never semantic tokens (see
[modes](modes.md)).

| Group | Names |
| --- | --- |
| Surface | `surface.canvas`, `surface.default`, `surface.raised`, `surface.overlay`, `surface.sunken`, `surface.inverse`, `surface.scrim` |
| Content | `content.default`, `content.muted`, `content.subtle`, `content.disabled`, `content.inverse`, `content.on-<fill>` |
| Border | `border.default`, `border.subtle`, `border.strong`, `border.input` (3 : 1), `border.focus`; widths `border.width`, `border.width-strong` |
| Intent | `neutral`, `brand`, `action`, `info`, `success`, `warning`, `danger`, `link` |
| Variant | `text`: the intent's colour used as text, for example `danger.text` |
| Emphasis | `subtle`, `default`, `strong` |
| State | `rest`, `hover`, `pressed`, `selected`, `disabled`, `focus` |
| Data | `data.categorical.<n>`, `data.sequential.<n>`, `data.diverging.<n>`, `decorative.<n>` |
| Space | `space.<n>`: a numbered scale whose steps and values the organisation chooses; `space.section`, `space.gutter` |
| Radius | `radius.control`, `radius.item`, `radius.panel`, `radius.overlay`, `radius.full` |
| Shadow (elevation) | `shadow.raised`, `shadow.overlay`, `shadow.dialog`; colour per mode in `shadow.color` |
| Opacity | `opacity.disabled`, `opacity.subtle`, `opacity.scrim` |
| Type | `font.body`, `font.display`, `font.mono`; a size ladder `font.size.<step>` with paired line heights `font.line-height.<step>`; weights `font.weight.light`, `font.weight.regular`, `font.weight.medium`, `font.weight.semibold`, `font.weight.bold`; text styles `text.body`, `text.body-small`, `text.meta`, `text.label`, `text.button`, `text.title-1` … `text.title-3`, `text.display` |
| Motion | `duration.instant`, `duration.fast`, `duration.base`, `duration.slow`; `easing.standard`, `easing.out`, `easing.emphasized` |
| Layer | `layer.sticky`, `layer.chrome`, `layer.scrim`, `layer.modal`, `layer.popover`, `layer.toast` |
| Size | `size.control-small` … `size.control-large`, `size.row`, `size.target-min`, `size.icon-small` … `size.icon-large`, `size.icon-stroke`, `focus.width`, `focus.offset` |
| Layout | breakpoints `breakpoint.compact`, `breakpoint.medium`, `breakpoint.expanded`, `breakpoint.wide` as data; `layout.content-max`, `layout.form-max`, `layout.measure` |

An intent combines with emphasis, variant and state, for example `action.default`, `action.hover`,
`danger.subtle`, `danger.text`, `content.on-action`. `selected` is a state, not an intent.

## Names not used in the core

`accent`, `primary`, `secondary`, `error` and `critical` mean different things in widely used
systems (decoration, links, a hover surface, a fill, a text tier). The core does not use them;
`brand` is the identity colour, `action` the colour of controls, `danger` both an error state and
a destructive action. [The translation table](../docs/translation.md) maps the names of other
systems, such as shadcn/ui, Material 3, Tailwind and Radix Colors, to this vocabulary.

## Own roles

- A design system MAY add roles, scales or modifiers. Their names MUST start with `x-`
  (`x-loyalty.default`), as own names do in every base, and SHOULD be listed with a reason in
  `extensions.md` next to `design-system.json` (see [the list of own names](#the-list-of-own-names)).
- An own role, variant or state takes the same place as a vocabulary name and works with every
  category and role: `surface.x-glass`, `surface.raised.x-glass`, `surface.raised.x-glass.hover`,
  `action.default.x-dragged`, `border.focus.x-on-action`. A state stays last. An own step of a fixed
  scale is allowed too (`font.weight.x-black`).
- Every segment of a token name MUST be lower-case ASCII letters, digits and hyphens, and no two
  names may become the same CSS variable or flat-value key (`radius.x-pill.hover` and
  `radius.x-pill-hover` collide).
- An own role enters the vocabulary only through a change to this specification.

## The list of own names

`extensions.md` lists every own name once, as a Markdown list item with the name, a colon and the
reason the vocabulary does not cover it; the name may stand in backticks, the reason may start or
continue on the indented lines below the item until a blank or unindented line, and other lines
are free text:

```markdown
# Extensions

- `x-loyalty`: the colour of the loyalty programme, which no intent means.
- `x-glass`: frosted panels of the kiosk app, a variant of `surface.raised`.
- `x-season`: a modifier for seasonal campaigns, with the contexts `summer` and `winter`.
```

An own name is every segment of a semantic token name that starts with `x-` (a category, role,
variant, state or scale step; the fill of `content.on-x-loyalty` is `x-loyalty`), every own
modifier and every own context. The check SHOULD warn about an own name that is used but not
listed, an entry without a reason, a name listed twice and a listed name that is not used; the list
documents the design system, and nothing breaks without it. One entry covers a name wherever it
is used. Colour primitives (`color.…`) are not semantic tokens and need no entry.

## Deprecated names

`deprecated` in [`vocabulary/v1.json`](../vocabulary/v1.json) maps a name the next major version
of the vocabulary removes to its replacement, for example `{"surface.sunken": "surface.canvas"}`.
The check SHOULD warn about every token that uses such a name, alone or followed by a variant or
state, and name the replacement. A design system deprecates its own tokens with DTCG
`$deprecated` ([checks](checks.md#versions)).

## Values

The vocabulary fixes names, never values. Which size is `body`, how large `radius.panel` is and
which hue `danger` takes are decisions of each organisation.
