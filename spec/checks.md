# Checks and versions

## Checks

A design system's check gate MUST verify:

- that the sources are valid DTCG 2025.10 and every reference resolves;
- that every semantic token name belongs to the [vocabulary](vocabulary.md) or starts with `x-`,
  and that no excluded name (`accent`, `primary`, `secondary`, `error`, `critical`) is used;
- every declared contrast pair in **every** permutation, composited over its surface where a
  colour has alpha, with the WCAG 2.2 ratios of the configured level: AA (default) text 4.5 : 1,
  large text and non-text 3 : 1; AAA text 7 : 1, large text 4.5 : 1, non-text 3 : 1;
- that scales are consistent: spacing ascending, the type ladder monotonic;
- that a rebuild of the same tag produces byte-identical outputs.

Products SHOULD use a lint for raw colour and length values outside the design system and, while
they still keep copies, a drift test against the released JSON.

## Versions

| Change | Version |
| --- | --- |
| A renamed or removed token, a changed meaning, a moved file in `dist/` | major, with a `$deprecated` alias kept for at least one minor version first |
| A new token, mode or output | minor |
| A new value with the same meaning | patch |

A value that breaks a contrast rule MUST fail the build; it is never released.
