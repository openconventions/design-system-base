# Checks and versions

## Checks

A design system's check gate MUST verify:

- that `design-system.json` validates against its schema, `VERSION` next to it holds a semantic
  version with an entry in `CHANGELOG.md` beside it, the text of its `licence` exists in `LICENSES/`
  of the repository, an embedded design system lives in `design/` of its product, and the brand
  release (vendored, or built into the product's `dist/brand/`) is a
  [supported brand release](#supported-brand-releases) that matches its manifest and carries the
  fields the pipeline reads beyond the manifest schema of brand-base (when it ships font files
  `fonts`, each with a `style` of `normal` or `italic`, a CSS weight and, if shipped, a `copyright`,
  the text of the brand's `licence` in `LICENSES/` and `RIGHTS.md`); a resolver set `brand` reads
  that release, and every context of a `brand` modifier reads only supported brand releases of the
  repository that match their manifests;
- that the sources are valid DTCG 2025.10 and every reference resolves;
- that every semantic token name belongs to the [vocabulary](vocabulary.md) or starts with `x-`
  (a category, or a role inside a known category), and that no excluded name (`accent`, `primary`,
  `secondary`, `error`, `critical`, also as `on-<name>`) is used;
- that every own name is listed with a reason in `extensions.md`, as
  [the list of own names](vocabulary.md#the-list-of-own-names) describes, with a warning for a
  listed name that is not used;
- that every semantic token exists in every permutation, and every modifier, context and own
  system setting follows [modes](modes.md);
- that every colour of every permutation, including those inside borders, shadows and gradients,
  has an sRGB value: an `srgb` colour or the `hex` fallback of another colour space;
- that every `content.on-<x>` has the fill `<x>.default` and a declared contrast pair on it;
- that the [required contents](contents.md#what-the-check-verifies) exist: each missing required
  token or group, a resolver without a modifier and a semantic token without a `$description`
  is an error with a hint;
- every declared contrast pair in **every** permutation, with the WCAG 2.2 ratios of the
  configured level: AA (default) text 4.5 : 1, large text and non-text 3 : 1; AAA text 7 : 1,
  large text 4.5 : 1, non-text 3 : 1. A pair's own `minimum` (such as 7 for body text) raises its
  ratio; one below the level's minimum for its kind is an error. A translucent foreground is
  composited over the background, a translucent background first over the pair's `over` token
  (default `surface.default`), which must be opaque. Ratios are computed in sRGB from the value
  the release ships, as in brand-base: the `hex` if given, which must match the sRGB components
  within one step per channel, else the components; a colour in another space needs its sRGB
  `hex` fallback. A ratio is never rounded up;
- that scales are consistent: `space.<n>` strictly ascending with `n`; durations `instant`,
  `fast`, `base`, `slow` and sizes `control-small` … `control-large`, `icon-small` …
  `icon-large` not decreasing; the type ladder `display`, `title-1` … `title-3`, `body`,
  `body-small` not increasing in font size;
- that a rebuild of the same tag produces byte-identical outputs.

Products SHOULD use a lint for raw colour and length values outside the design system and, while
they still keep copies, a drift test against the released JSON.

## Supported brand releases

This version of design-system-base supports brand releases built with brand-base
`>=0.1.0 <0.2.0`: the `standard` of the brand release's manifest MUST name
`openconventions/brand-base` in a version from 0.1.0 up to, but not including, 0.2.0 (so no
pre-release of 0.2.0 either), and the manifest MUST validate against the manifest schema of
brand-base, which includes the release manifest of common. The release of design-system-base ships
that schema in `schemas/brand-base/v1/manifest.schema.json`, so the check needs no network. A
brand release of another standard, of a version outside the range or with a manifest that does not
follow the schema is an error with a hint.

A release of design-system-base supports one minor version of brand-base at a time: the one whose
release it vendors and whose manifest schema it ships, from its first patch version up to, but not
including, the next minor version, because only that schema describes the manifest. A brand
release of a later minor version needs a release of design-system-base that ships its schema.
Moving to another minor version of brand-base drops the previous one and is a breaking change
([versions](#versions)).

## Versions

| Change | Version |
| --- | --- |
| A renamed or removed token, a changed meaning, a moved file in `dist/` | major, with a `$deprecated` alias kept for at least one minor version first |
| A new token, mode or output | minor |
| A new value with the same meaning | patch |
| Supporting another minor version of brand-base ([supported brand releases](#supported-brand-releases)) | major (a minor before 1.0.0) |

Before 1.0.0 a minor version may break, as Semantic Versioning allows. A value that breaks a
contrast rule MUST fail the build; it is never released.

A token's DTCG `$deprecated` (`true` or the reason with its replacement) MUST reach products: it
stays on the token in `json/tokens.json`, and the reference pipeline writes it as `@deprecated` in
`ts/tokens.ts` and as a comment before the variable in `css/tokens.css`. The build SHOULD compare
with the previous release (`ds.py build --since <previous dist>`) and fail for a token removed
without a major version, or in a major version without a `$deprecated` in the previous release.

For a first migration, when products still use the names of the time before (CSS variables of
an earlier design system, or tokens of a previous release under other names), `--since` also takes
a name map, a JSON file of old names and the new tokens they became, alone or next to the previous
release:

```json
{ "--brand-blue": "action.default", "radius.card": "radius.panel" }
```

Every new token MUST exist in the release, and the section `Migration` of the version's changelog
entry MUST name each old name with its new token on one line, such as
`` - `--brand-blue` → `action.default` ``. A token of the previous release that the map names is
renamed, not removed: it needs no earlier `$deprecated`, but still a major version (a minor before
1.0.0).

The release notes of a version are its section in `CHANGELOG.md` ([Keep a Changelog
1.1.0](https://keepachangelog.com/en/1.1.0/)); a major version MUST have a section `Migration`
that says what products change ([releases][releases]).

[releases]: ../external/common/spec/releases.md#changelog
