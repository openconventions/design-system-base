# Design-system specification

Version 0.1.0 (draft). This specification defines a design system that sits between a brand and
the products that use it: semantic tokens with one vocabulary, modes, generated outputs for every
platform, base styles and interaction contracts.

The conformance language of the [handbook specification][handbook-spec] applies: BCP 14 key words
in capitals are normative.

[handbook-spec]: https://github.com/openconventions/handbook-base/blob/main/spec/README.md

## Principles

- **Token-first.** Tokens in the [DTCG format 2025.10][dtcg], modes through the
  [DTCG resolver module][resolver]. A component library is optional.
- **One vocabulary.** Every design system uses the same role names; each uses the subset it needs
  and may add its own roles with a prefix.
- **Outcomes, not techniques.** The specification asks for results (modes switch by selector and
  system setting); how a converter produces them is up to the implementation.
- **Nothing hard-coded that varies.** Units, sizes, breakpoints, the meaning of colours and the
  number of themes belong to each organisation.

[dtcg]: https://www.designtokens.org/tr/2025.10/format/
[resolver]: https://www.designtokens.org/tr/2025.10/resolver/

## Documents

1. [Contents](contents.md): what a design system must, should and may define.
2. [Vocabulary](vocabulary.md): role names, scales and the extension rule.
3. [Modes](modes.md): modifiers, nesting and accent overrides.
4. [Outputs](outputs.md): files per platform and the profiles "separate" and "embedded".
5. [Checks and versions](checks.md): contrast, naming, reproducibility and versioning.

The vocabulary in machine-readable form lives in [`vocabulary/v1.json`](../vocabulary/v1.json),
schemas in [`schemas/v1/`](../schemas/v1/).
