# design-system-base

The base for a design system between a brand and its products: semantic tokens with one
vocabulary, modes such as light and dark, generated outputs for web, React Native, e-mail and
native platforms, base styles and interaction contracts.

It is token-first. Tokens use the DTCG format 2025.10 and its resolver module; products keep their
own components and frameworks and share names, values and rules.

> Status: draft 0.1.0. The specification, vocabulary, configuration schema and the reference
> pipeline (`tools/ds.py` with Terrazzo) exist; further platform outputs follow.

## Quick start

1. Vendor the brand release (`external/brand/`) and this base's release
   (`external/design-system-base/`, the `dist/` of a tag).
2. Write primitives and semantic tokens that reference the brand, and describe modes in a resolver
   file with a set `semantic` ([modes](spec/modes.md)).
3. Configure name, licence, contrast pairs and outputs in `design-system.json`
   ([outputs](spec/outputs.md), [checks](spec/checks.md)), with the licence text in `LICENSES/`,
   and list own `x-` names with a reason in `extensions.md` ([vocabulary](spec/vocabulary.md)).
4. Install the pinned Terrazzo into `.ds-tools/` (git-ignored; the only step that needs
   network), then check and build:

```sh
python3 external/design-system-base/tools/ds.py install .
python3 external/design-system-base/tools/ds.py check .
python3 external/design-system-base/tools/ds.py build .
```

`build` writes `dist/`; an embedded design system (`design/` of a product) is built into the
product's `dist/design-system/` and reads its embedded brand from the product's `dist/brand/`.

A complete example is the fictional Example Co in
[`tests/fixtures/example-co/`](tests/fixtures/example-co/design-system.json).

## Working on this repository

Inside the dev shell (`nix develop` or direnv), `scripts/check` is the gate; it installs the pinned
Terrazzo once (`npm ci --ignore-scripts`, the only step that needs network), runs the tests in
`tests/` and checks that `dist/` is fresh. `scripts/build` rebuilds `dist/`, the release that
design systems vendor.

## Documentation

| I want to … | Read |
| --- | --- |
| know what a design system must define | [spec/contents.md](spec/contents.md) |
| name a token or add an own role | [spec/vocabulary.md](spec/vocabulary.md) |
| know where a design system can extend this base | [spec/README.md](spec/README.md#extension-points), the [extension model](https://github.com/openconventions/handbook-base/blob/main/spec/extension-model.md) |
| add light, dark, high contrast or a tenant accent | [spec/modes.md](spec/modes.md) |
| know which files products get | [spec/outputs.md](spec/outputs.md) |
| know what the checks and version numbers mean | [spec/checks.md](spec/checks.md) |
| read the vocabulary as data | [vocabulary/v1.json](vocabulary/v1.json) |

## Licence

Code and schemas: Apache-2.0. Specification, vocabulary and documentation: CC BY 4.0. The
release in `dist/` carries both licence texts and its own `REUSE.toml`.
