# design-system-base

A design system between a brand and its products, for organisations whose products share
colours, type, spacing and modes such as light and dark. Part of
[Open Conventions][open-conventions]: shared, versioned conventions for handbooks, brands and
design systems.

> [!NOTE]
> Pre-release, draft 0.1.0. Nothing is published yet; links to other Open Conventions
> repositories work once they are.

For any organisation whose work lives in at least one repository: a company with several apps, a
club with a website and a newsletter, an agency for its clients. It is token-first: tokens are
named design values in the DTCG format 2025.10, modes come from its resolver module, and products
keep their own UI components and frameworks. It builds on a brand release of brand-base, in a
[supported version](spec/checks.md#supported-brand-releases).

You get:

- **One vocabulary**: semantic tokens with shared names, read from the brand's roles, with
  contrast checked in every mode.
- **Outputs that switch modes**: CSS variables that switch by attribute and system setting, and
  flat values (`ts/tokens.ts`) for platforms without CSS, such as React Native or e-mail.
- **A release for products**: the tokens, base styles and interaction contracts, the brand's fonts
  with their licences and a catalogue page; front-end developers start with
  [products](spec/products.md).

## Quick start

You need: Python 3.11 or later with `jsonschema` 4.18 or later, Node.js 20.12 or later with npm for
the pinned Terrazzo, and [vendir](https://carvel.dev/vendir/) to vendor releases.

### With an agent

Give your agent the skill [`adopt-open-conventions`][skill] of handbook-base, for example: "Set up
our design system with the skill adopt-open-conventions." It asks you the decisions that are yours,
then runs the commands below with `--json` ([findings][tooling]) and proves the result.

### By hand

1. Get the releases: the `dist/` folder of your brand release, vendored as `external/brand/`, and
   that of a design-system-base tag, vendored as `external/design-system-base/` (entries in
   `vendir.yml`, then `vendir sync`; the skill's [design-system reference][skill-ds] has them).
2. Write a design system that checks and builds at once. The owner chooses the licence: an SPDX
   identifier, or `LicenseRef-<name>` for own terms. `--embedded` writes into `design/` of the one
   product that uses it. What `init` writes is in [its documentation](docs/reference-tool.md#init).

   ```sh
   python3 external/design-system-base/tools/ds.py init . --licence <id> --copyright "<year> <holder>"
   python3 external/design-system-base/tools/ds.py install .    # Terrazzo; the only step that needs network
   ```

3. Add the tokens the products need to `src/semantic.tokens.json` and the modes to `src/modes/`,
   replace the licence placeholder in `LICENSES/` and describe the release in `CHANGELOG.md`.
4. Check until it reports no error or warning (each finding says what to change), then build the
   release into `dist/`:

   ```sh
   python3 external/design-system-base/tools/ds.py check .
   python3 external/design-system-base/tools/ds.py build .
   ```

## What you can adapt

- The roles of the [vocabulary](spec/vocabulary.md) you need, and own names with `x-`, each listed
  with a reason in `extensions.md`.
- Further [modes](spec/modes.md): `contrast`, `motion`, `density`, `brand`, `platform` and own
  modifiers.
- Further [outputs](spec/outputs.md) (`ts`, `catalog`), the contrast level `AAA`, an own minimum per
  contrast pair and the CSS `prefix`.
- `$deprecated` on tokens before a major version removes them, and a name map for a first migration
  ([versions](spec/checks.md#versions)).

Each place with its document: [extension model](spec/README.md#extension-model).

## Documentation

| I want to … | Read |
| --- | --- |
| find every document, and where a design system can extend this base | [spec/README.md](spec/README.md) |
| know what a design system must define | [spec/contents.md](spec/contents.md) |
| name a token or add an own role | [spec/vocabulary.md](spec/vocabulary.md), as data in [vocabulary/v1.json](vocabulary/v1.json) |
| add light, dark, high contrast or a tenant accent | [spec/modes.md](spec/modes.md) |
| know which files products get | [spec/outputs.md](spec/outputs.md) |
| know what the checks and version numbers mean | [spec/checks.md](spec/checks.md) |
| use the tokens in a product | [spec/products.md](spec/products.md) |
| look up the commands, options and mechanics of `ds.py`, or a term | [docs/reference-tool.md](docs/reference-tool.md), the [glossary][glossary] |

## Example

A complete example is the fictional Example Co in
[`tests/fixtures/example-co/`](tests/fixtures/example-co/design-system.json); it uses every base in
[examples][examples].

## Working on this repository

Inside the dev shell (`nix develop` or direnv), `scripts/check` is the gate and `scripts/build`
rebuilds `dist/`, the release that design systems vendor. The rules for people and agents, and how
this repository vendors common and brand-base, are in [AGENTS.md](AGENTS.md); how to contribute is
in [CONTRIBUTING][contributing].

## Licence

Code and schemas: Apache-2.0. Specification, vocabulary and documentation: CC BY 4.0.
See [`REUSE.toml`](REUSE.toml) and [`LICENSES/`](LICENSES/); every release carries its licence
texts and a `REUSE.toml` of its own.

[open-conventions]: https://github.com/openconventions
[examples]: https://github.com/openconventions/examples
[contributing]: https://github.com/openconventions/.github/blob/main/CONTRIBUTING.md
[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions
[skill-ds]: https://github.com/openconventions/handbook-base/blob/main/skills/adopt-open-conventions/references/design-system.md
[tooling]: external/common/spec/tooling.md
[glossary]: external/common/spec/glossary.md
