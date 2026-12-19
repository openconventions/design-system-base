# design-system-base

The base for a design system between a brand and its products: semantic tokens with one
vocabulary, modes such as light and dark, generated outputs for web, React Native, e-mail and
native platforms, base styles and interaction contracts.

It is token-first. Tokens use the DTCG format 2025.10 and its resolver module; products keep their
own components and frameworks and share names, values and rules.

> Status: draft 0.1.0. The specification, vocabulary and configuration schema exist; the reference
> pipeline (Terrazzo with a per-mode contrast check and a flat-values plugin) follows.

## Quick start

1. Vendor the brand release and write semantic tokens that reference it.
2. Describe modes in a resolver file ([modes](spec/modes.md)).
3. Configure prefix, contrast pairs and outputs in `design-system.json`
   ([outputs](spec/outputs.md), [checks](spec/checks.md)).

## Documentation

| I want to … | Read |
| --- | --- |
| know what a design system must define | [spec/contents.md](spec/contents.md) |
| name a token or add an own role | [spec/vocabulary.md](spec/vocabulary.md) |
| add light, dark, high contrast or a tenant accent | [spec/modes.md](spec/modes.md) |
| know which files products get | [spec/outputs.md](spec/outputs.md) |
| know what the checks and version numbers mean | [spec/checks.md](spec/checks.md) |
| read the vocabulary as data | [vocabulary/v1.json](vocabulary/v1.json) |

## Licence

Code and schemas: Apache-2.0. Specification, vocabulary and documentation: CC BY 4.0.
