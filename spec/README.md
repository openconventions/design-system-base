# Design-system specification

Version 0.1.0 (draft). This specification defines a design system that sits between a brand and
the products that use it: semantic tokens with one vocabulary, modes, generated outputs for every
platform, base styles and interaction contracts.

The conformance language of the [shared specification][common-spec] applies: BCP 14 key words
in capitals are normative. Terms such as placement, mode, modifier, context, permutation, surface,
variant and UI component have one meaning across Open Conventions, defined in the
[glossary][glossary].

[common-spec]: ../external/common/spec/README.md
[glossary]: ../external/common/spec/glossary.md

## Principles

- **Token-first.** Tokens in the [DTCG format 2025.10][dtcg], modes through the
  [DTCG resolver module][resolver]. A library of UI components is optional.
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
4. [Outputs](outputs.md): files per platform and the placements "separate" and "embedded".
5. [Checks and versions](checks.md): contrast, naming, reproducibility and versioning.
6. [Products](products.md) (informative): how front-end developers use the tokens.

The vocabulary in machine-readable form lives in [`vocabulary/v1.json`](../vocabulary/v1.json),
schemas in [`schemas/v1/`](../schemas/v1/).

## Reference implementation

The reference pipeline is `tools/ds.py` with Terrazzo; how it behaves, with its command lines,
limits and mechanics, is in [its documentation](../docs/reference-tool.md), shipped with every
release.

## Extension points

A design system specialises this base with the six steps of the
[extension model][extension-model] of common:

| Step | In a design system |
| --- | --- |
| Vocabulary and schema | [`vocabulary/v1.json`](../vocabulary/v1.json) and [`config.schema.json`](../schemas/v1/config.schema.json). |
| Selection | The roles it needs from the vocabulary; reserved modifiers and their contexts; the outputs; the placement `separate` or `embedded`. |
| Parameters with defaults | Contrast `level` (`AA`), a contrast pair's `kind` (`text`), `over` (`surface.default`) and `minimum` (the level's, only raised), the CSS `prefix` (`ds`), the `placement` (`separate`); units, scales and values are its own. |
| Own additions with `x-` | Categories, roles, variants, states and scale steps ([vocabulary](vocabulary.md#own-roles)); own modifiers and own contexts of reserved ones, with own system settings ([modes](modes.md#switching-and-nesting)); each listed with a reason in `extensions.md`. Data outside the vocabulary, such as print values, goes into DTCG `$extensions`. |
| Deviation with a reason | None: the contrast ratios come from WCAG 2.2 and the other checks keep outputs consistent; a need the vocabulary misses is an own name, not a deviation. |
| A built release referenced instead of copied | Products take `dist/` with its manifest, `SHA256SUMS`, licences and `REUSE.toml` ([outputs](outputs.md)) and never copy values. |

Deliberately not extensible, because no plausible use needs it yet:

- **Own outputs.** `outputs` lists the outputs of this base, each built by the reference
  pipeline. An output for another platform is built by the organisation's own tooling from
  `json/tokens.json`, which holds every permutation; shipping it inside the release would need a
  plug-in interface of the pipeline, which waits for a pilot that needs one. Native platforms go
  through the `platform` modifier and its free contexts. The [outputs](outputs.md) are fixed for
  this version: a further one, such as a React wrapper of the tokens, a Tailwind theme or a native
  platform, could come later as a MAY output in a minor version of this base, together with its
  build in the reference pipeline; until then products wrap `ts/tokens.ts` or `css/tokens.css` in
  their framework themselves.
- **Own contrast levels or methods.** `AAA` covers stricter needs; other methods (APCA) are not a
  stable standard yet.
- **Ordering of own scales.** Own scale steps are not checked for order; declaring the order of
  an own scale would be over-engineering.
- **Excluded names.** They are excluded so that names mean the same in every design system; an
  own name with `x-` takes their place.
- **A design system built on another one** (a group and its members), like a child brand: possible
  later, not needed now.

[extension-model]: ../external/common/spec/extension-model.md
