# design-system-base

The base for a design system between a brand and its products: semantic tokens with one
vocabulary, modes such as light and dark, generated outputs for web, React Native, e-mail and
native platforms, base styles and interaction contracts.

It is token-first. Tokens use the DTCG format 2025.10 and its resolver module; products keep their
own UI components and frameworks and share names, values and rules.

> Status: draft 0.1.0. The specification, vocabulary, configuration schema and the reference
> pipeline (`tools/ds.py` with Terrazzo) exist; further platform outputs follow.

## Who it is for

Any organisation whose products share colours, type, spacing and modes such as light and dark,
and whose work lives in at least one repository: a company with several apps, a club with a
website and a newsletter, an agency for its clients. It needs a brand release of brand-base, in a
[supported version](spec/checks.md#supported-brand-releases). What
you get is one release built from the brand: semantic tokens with checked contrast in every mode,
CSS variables that switch by attribute and system setting, flat values for platforms without
CSS, the brand's fonts with their licences and a catalogue page. Front-end developers start with
[products](spec/products.md): token names, the mapping from the brand's roles and a page that
uses the tokens.

## Requirements

Python 3.11 or later with `jsonschema` 4.18 or later, and Node.js 20.12 or later with npm for the
pinned Terrazzo. `install` is the only step that needs network.

## By hand

1. Copy `dist/` of a brand release into your repository as `external/brand/`, and `dist/` of a
   design-system-base release (a tag) as `external/design-system-base/`.
2. `python3 external/design-system-base/tools/ds.py init . --licence <id> --copyright "<year>
   <holder>"` writes a design system that checks and builds at once. The owner chooses the
   licence: an SPDX identifier, or `LicenseRef-<name>` for own terms. `--embedded` writes into
   `design/` of the one product that uses it.
3. `python3 external/design-system-base/tools/ds.py install .` installs the pinned Terrazzo into
   `.ds-tools/`.
4. Add the tokens the products need to `src/semantic.tokens.json` and the modes to
   `src/modes/`, replace the licence placeholder in `LICENSES/` and describe the release in
   `CHANGELOG.md`.
5. `python3 external/design-system-base/tools/ds.py check .` until it reports no error or
   warning; each finding says what to change.
6. `python3 external/design-system-base/tools/ds.py build .` writes the release into `dist/`.

`init` writes `design-system.json`, `VERSION` 0.1.0 with its entry in `CHANGELOG.md`, a resolver
with the sets `brand`, `primitive` and `semantic` and the modifier `colorScheme` (`dark` only if
the brand has a dark context), semantic tokens with the
[required contents](spec/contents.md#what-the-check-verifies) (colours read from the brand's
roles, starter values for the rest, to be changed), `extensions.md`,
`LICENSES/`, `REUSE.toml`, `.gitignore`, `.gitattributes` and a section "Commands" in
`AGENTS.md`. It never replaces a file and refuses a folder that is not empty unless `--force`
adds the missing files only. A licence text `init` does not ship (always for `LicenseRef-…`) is a
placeholder that `check` warns about until it is replaced.

## With an agent

Agents adopting Open Conventions follow the skill [`adopt-open-conventions`][skill]; it vendors
the brand release and design-system-base and runs the same commands with `--json`:

```sh
python3 external/design-system-base/tools/ds.py init . --licence <id> --copyright "<holder line>"
python3 external/design-system-base/tools/ds.py install .
python3 external/design-system-base/tools/ds.py check . --json
python3 external/design-system-base/tools/ds.py build .
```

Findings, `--json` and exit codes follow the [tooling contract][tooling] of Open Conventions.
Terms such as placement, mode, modifier, context and permutation are defined in the
[glossary][glossary].

[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions
[tooling]: https://github.com/openconventions/common/blob/main/spec/tooling.md
[glossary]: https://github.com/openconventions/common/blob/main/spec/glossary.md

## Extension points (optional)

Everything beyond the steps above is optional and goes where the
[extension points](spec/README.md#extension-points) say:

- the roles of the [vocabulary](spec/vocabulary.md) a design system needs, and own names with
  `x-`, each listed with a reason in `extensions.md`;
- further [modes](spec/modes.md): `contrast`, `motion`, `density`, `brand`, `platform` and own
  modifiers, with own system settings;
- further [outputs](spec/outputs.md) (`ts`, `catalog`), the contrast level `AAA` and the CSS
  `prefix`;
- an own minimum ratio per contrast pair (`minimum`, such as 7 for body text);
- `$deprecated` on tokens before a major version removes them, checked with
  `build --since <previous dist>`, and a name map for a first migration
  (`build --since <names>.json`, [versions](spec/checks.md#versions)).

A complete example is the fictional Example Co in
[`tests/fixtures/example-co/`](tests/fixtures/example-co/design-system.json).

## Working on this repository

Inside the dev shell (`nix develop` or direnv), `scripts/check` is the gate; it installs the pinned
Terrazzo once (`npm ci --ignore-scripts`, the only step that needs network), runs the tests in
`tests/` and checks that `dist/` is fresh. `scripts/build` rebuilds `dist/`, the release that
design systems vendor, with `VERSION`, `CHANGELOG.md`, `spec/` and `docs/reference-tool.md`.

The release library `oc_release.py`, the code the tools share `oc_tools.py`, the manifest and
findings schemas and the specifications shared by every base live in
[common](https://github.com/openconventions/common). This repository vendors its release with vendir
into `external/common/` (`vendir sync`), and `scripts/check` verifies it against its manifest and,
while `vendir.yml` names the directory `../common/dist`, against that folder; the comparison ends
when the source becomes a git tag. Until common is published, `vendir.yml` names the directory
`../common/dist`; after its first release the source becomes a `git` source pinned to a tag
`vX.Y.Z`. Every release of design-system-base ships `tools/oc_release.py` and `tools/oc_tools.py`,
the schemas of common in `schemas/common/v1/` and its specification in `spec/common/`, so a vendored
design-system-base needs nothing else. The release of brand-base is vendored the same way into
`external/brand-base/` (`../brand-base/dist` until it is published); design-system-base ships its
manifest schema in `schemas/brand-base/v1/`, against which `ds.py` checks a brand release offline
([supported brand releases](spec/checks.md#supported-brand-releases)).

## Documentation

| I want to … | Read |
| --- | --- |
| know what a design system must define | [spec/contents.md](spec/contents.md) |
| name a token or add an own role | [spec/vocabulary.md](spec/vocabulary.md) |
| know where a design system can extend this base | [spec/README.md](spec/README.md#extension-points), the [extension model](https://github.com/openconventions/common/blob/main/spec/extension-model.md) |
| add light, dark, high contrast or a tenant accent | [spec/modes.md](spec/modes.md) |
| know which files products get | [spec/outputs.md](spec/outputs.md) |
| know what the checks and version numbers mean | [spec/checks.md](spec/checks.md) |
| look up the commands, options and mechanics of `ds.py` | [docs/reference-tool.md](docs/reference-tool.md) |
| use the tokens in a product | [spec/products.md](spec/products.md) |
| know what a term means | the [glossary][glossary] |
| read the vocabulary as data | [vocabulary/v1.json](vocabulary/v1.json) |

## Licence

Code and schemas: Apache-2.0. Specification, vocabulary and documentation: CC BY 4.0. The
release in `dist/` carries both licence texts and its own `REUSE.toml`.
