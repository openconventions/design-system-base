# Vocabulary

## Grammar

Semantic token paths follow `<category>.<role>[.<variant>][.<state>]`; the spelling per platform
(kebab-case, camelCase) comes from the converter.

| Group | Names |
| --- | --- |
| Surface | `surface.canvas`, `surface.default`, `surface.raised`, `surface.overlay`, `surface.sunken`, `surface.inverse`, `surface.scrim` |
| Content | `content.default`, `content.muted`, `content.subtle`, `content.disabled`, `content.inverse`, `content.on-<fill>` |
| Border | `border.default`, `border.subtle`, `border.strong`, `border.input` (3 : 1), `border.focus` |
| Intent | `neutral`, `brand`, `action`, `info`, `success`, `warning`, `danger`, `link` |
| Variant | `text`: the intent's colour used as text, for example `danger.text` |
| Emphasis | `subtle`, `default`, `strong` |
| State | `rest`, `hover`, `pressed`, `selected`, `disabled`, `focus` |
| Data | `data.categorical.<n>`, `data.sequential.<n>`, `data.diverging.<n>`, `decorative.<n>` |
| Space | `space.<n>`: a numbered scale whose steps and values the organisation chooses; `space.section`, `space.gutter` |
| Radius | `radius.control`, `radius.item`, `radius.panel`, `radius.overlay`, `radius.full` |
| Shadow | `shadow.raised`, `shadow.overlay`, `shadow.dialog`; colour per mode in `shadow.color` |
| Type | `font.body`, `font.display`, `font.mono`; a size ladder with paired line heights; text styles `body`, `body-small`, `meta`, `label`, `button`, `title-1` … `title-3`, `display` |
| Motion | `duration.instant`, `duration.fast`, `duration.base`, `duration.slow`; `easing.standard`, `easing.out`, `easing.emphasized` |
| Layer | `layer.sticky`, `layer.chrome`, `layer.scrim`, `layer.modal`, `layer.popover`, `layer.toast` |
| Size | `size.control-small` … `size.control-large`, `size.row`, `size.target-min`, `size.icon-small` … `size.icon-large`, `size.icon-stroke`, `focus.width`, `focus.offset` |
| Layout | breakpoints `compact`, `medium`, `expanded`, `wide` as data; `layout.content-max`, `layout.form-max`, `layout.measure` |

An intent combines with emphasis, variant and state, for example `action.default`, `action.hover`,
`danger.subtle`, `danger.text`, `content.on-action`. `selected` is a state, not an intent.

## Names not used in the core

`accent`, `primary`, `secondary`, `error` and `critical` mean different things in widely used
systems (decoration, links, a hover surface, a fill, a text tier). The core does not use them;
`brand` is the identity colour, `action` the colour of controls, `danger` both an error state and
a destructive action. The documentation keeps a translation table to other systems.

## Own roles

- A design system MAY add roles, scales or modifiers. Their names MUST start with `x-`
  (`x-loyalty.default`), as own names do in every base, and MUST be listed with a reason in
  `extensions.md`.
- An own role enters the vocabulary only through a change to this specification.

## Values

The vocabulary fixes names, never values. Which size is `body`, how large `radius.panel` is and
which hue `danger` takes are decisions of each organisation.
