# Checks and versions

## Checks

A design system's check gate MUST verify:

- that `design-system.json` validates against its schema, `VERSION` next to it holds a semantic
  version with an entry in `CHANGELOG.md` beside it (a missing entry is a warning until the build),
  the text of its `licence` exists in `LICENSES/` of the repository, an embedded design
  system lives in `design/` of its product, and the brand release (vendored, or built into the
  product's `dist/brand/`) is a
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
  [the list of own names](vocabulary.md#the-list-of-own-names) describes, as warnings;
- that every semantic token exists in every permutation, and every modifier, context and own
  system setting follows [modes](modes.md);
- that every colour of every permutation, including those inside borders, shadows and gradients,
  has an sRGB value: an `srgb` colour or the `hex` fallback of another colour space;
- that every `content.on-<x>` has the fill `<x>.default` and a declared contrast pair on it;
- that the [core contents](contents.md#what-the-check-verifies) exist: each missing core token or
  group, a resolver without a modifier and a semantic token without a `$description` is a warning
  with a hint;
- every declared contrast pair in **every** permutation, with the WCAG 2.2 ratios of the
  configured level: AA (default) text 4.5 : 1, large text and non-text 3 : 1; AAA text 7 : 1,
  large text 4.5 : 1, non-text 3 : 1. A pair's own `minimum` (such as 7 for body text) raises its
  ratio; one below the level's minimum for its kind is an error. A translucent foreground is
  composited over the background, a translucent background first over the pair's `over` token
  (default `surface.default`), which must be opaque. Ratios are computed in sRGB from the value
  the release ships, as in brand-base: the `hex` if given, which must match the sRGB components
  within one step per channel, else the components; a colour in another space needs its sRGB
  `hex` fallback. A ratio is never rounded up;
- that scales are consistent, as warnings: `space.<n>` strictly ascending with `n`; durations
  `instant`, `fast`, `base`, `slow` and sizes `control-small` … `control-large`, `icon-small` …
  `icon-large` not decreasing; the type ladder `display`, `title-1` … `title-3`, `body`,
  `body-small` not increasing in font size.

Building the same tag again with the pinned tools SHOULD give the same files, so that anyone can see
that a release comes from its sources.

Products SHOULD use a lint for raw colour and length values outside the design system and, while
they still keep copies, a drift test against the released JSON.

## Supported brand releases

The manifest of a brand release MUST name `openconventions/brand-base` as its `standard` and have
what the manifest schema of brand-base asks for, which includes the release manifest of common. The
release of design-system-base ships that schema in `schemas/brand-base/v1/manifest.schema.json`, so
the check needs no network. A brand is not refused because it is newer: the check ignores
fields it does not know, warns about a brand built with a newer brand-base than the one whose schema
it ships (0.5) and refuses only one built with a newer major version
([releases][releases-contract]).

[releases-contract]: ../external/common/spec/releases.md#the-dist-contract

## Versions

| Change | Version |
| --- | --- |
| A renamed or removed token, a changed meaning, a moved file in `dist/` | major, with a `$deprecated` alias kept for at least one minor version first |
| A new token, mode or output | minor |
| A new value with the same meaning | patch |

Before 1.0.0 a minor version may break, as Semantic Versioning allows. A value that breaks a
contrast rule MUST fail the build; it is never released.

A token's DTCG `$deprecated` (`true` or the reason with its replacement) MUST reach products: it
stays on the token in `json/tokens.json`, and the reference tool writes it as `@deprecated` in
`ts/tokens.ts` and as a comment before the variable in `css/tokens.css`. The build SHOULD compare
with the previous release and fail for a token removed without a major version, or in a major
version without a `$deprecated` in the previous release.

For a first migration, when products still use the names of the time before (CSS variables of
an earlier design system, or tokens of a previous release under other names), the comparison also
takes a name map, a JSON file of old names and the new tokens they became, alone or next to the previous
release:

```json
{ "--brand-blue": "action.default", "radius.card": "radius.panel", "--brand-status-open": null }
```

Every new token MUST exist in the release. `null` marks an old name that has no token any more,
such as a value that moved into a product or the brand. The section `Migration` of the version's
changelog entry SHOULD name each old name with its new token on one line, such as
`` - `--brand-blue` → `action.default` ``, and each name mapped to `null` with the reason, such as
`` - `--brand-status-open`: moved to the product ``; the check warns about a missing line. The
CSS variables of a brand release that held product values before the brand moved onto brand-base
count as names of the time before. A token of the previous release that the map names is
renamed, not removed: it needs no earlier `$deprecated`, but still a major version (a minor before
1.0.0).

The release notes of a version are its section in `CHANGELOG.md` ([Keep a Changelog
1.1.0](https://keepachangelog.com/en/1.1.0/)); a major version after an earlier release MUST have a
section `Migration` that says what products change ([releases][releases]).

[releases]: ../external/common/spec/releases.md#changelog
