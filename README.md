# design-system-base

The base for a design system between a brand and its products: semantic tokens with one
vocabulary, modes such as light and dark, generated outputs for web, React Native, e-mail and
native platforms, base styles and interaction contracts.

It is token-first. Tokens use the DTCG format 2025.10 and its resolver module; products keep their
own components and frameworks and share names, values and rules.

> Status: draft 0.1.0. The specification, vocabulary, configuration schema and the reference
> pipeline (`tools/ds.py` with Terrazzo) exist; further platform outputs follow.

## Minimal path

Agents start with the skill [`adopt-open-conventions`][skill] of handbook-base. Vendor the brand
release into `external/brand/` and this base's release (the `dist/` of a tag) into
`external/design-system-base/`, then:

```sh
python3 external/design-system-base/tools/ds.py init . --licence LicenseRef-Example-Co \
  --copyright "2026 Example Co"
python3 external/design-system-base/tools/ds.py install .
python3 external/design-system-base/tools/ds.py check . --json
python3 external/design-system-base/tools/ds.py build .
```

[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions

`init` writes a design system that checks and builds at once: `design-system.json`, `VERSION`
0.1.0, a resolver with the sets `brand`, `primitive` and `semantic` and the modifier
`colorScheme` (`dark` only if the brand has a dark context), semantic tokens read from the brand's
roles, `extensions.md`, `LICENSES/`, `REUSE.toml` and `.gitignore`. `--licence` and
`--copyright` are required; it also takes `--name`, `--title`, `--brand` and `--embedded` (in
`design/` of a product, built into the product's `dist/design-system/` from its `dist/brand/`),
never replaces a file and refuses a folder that is
not empty unless `--force` adds the missing files only. A licence text `init` does not ship
(always for `LicenseRef-…`) is a placeholder that `check` warns about until it is replaced.
`install` is the only step that needs network.

With `--json`, every command prints one JSON object with its findings (`level`, `where`,
`message` and a `hint` how to fix it), as the findings schema of handbook-base describes, which
the release ships in `schemas/handbook-base/v1/`; the exit code is 0 without errors, 1 with
errors and 2 for a usage error or when the tool could not run
([reference pipeline](spec/outputs.md#reference-pipeline)).

## Extension points (optional)

Everything beyond the minimal path is optional and goes where the
[extension points](spec/README.md#extension-points) say:

- the roles of the [vocabulary](spec/vocabulary.md) a design system needs, and own names with
  `x-`, each listed with a reason in `extensions.md`;
- further [modes](spec/modes.md): `contrast`, `motion`, `density`, `brand`, `platform` and own
  modifiers, with own system settings;
- further [outputs](spec/outputs.md) (`ts`, `catalog`), the contrast level `AAA` and the CSS
  `prefix`.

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
