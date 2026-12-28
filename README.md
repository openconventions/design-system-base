<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)"
    srcset="external/brand/logo/svg/open-conventions-logo-horizontal-color-on-dark.svg">
  <img alt="Open Conventions" width="340"
    src="external/brand/logo/svg/open-conventions-logo-horizontal-color-on-light.svg">
</picture>

# design-system-base

**One set of design tokens between your brand and your products.**<br>
For organisations whose products share colours, type, spacing and modes such as light and dark.

[Quick start](#-quick-start) ·
[Documentation](#-documentation) ·
[Example][examples] ·
[Open&nbsp;Conventions][open-conventions]

<sub>Pre-release: formats can still change before 1.0.</sub>

</div>

## 🌱 What you get

- **One vocabulary.** Shared names for design tokens, the named values behind a design, in the open
  DTCG format.
- **Modes that switch.** Light, dark, high contrast and more, by system setting or attribute.
- **Checked contrast.** Every mode is tested, not only the default.
- **One release for products.** CSS variables and the fonts of your brand, and if you want TypeScript
  values and a catalogue page.

Products keep their own components and frameworks.

## 🚀 Quick start

You need a brand release built with [brand-base]. Then give your agent the skill
[`adopt-open-conventions`][skill] and say:

> Set up our design system with the skill adopt-open-conventions.

It asks for the decisions that are yours, sets up the rest and proves the result.

You would rather do it yourself? Follow the [quick start by hand](docs/quick-start.md).

## 🧭 How it works

1. Your design system reads colours and fonts from your brand release.
2. You add the tokens your products need, and the modes that change them.
3. The tool `ds.py` checks them and builds one release.
4. Products keep an unchanged, checked copy of that release and use its tokens.

## 🔧 Make it yours

- **Choose** the roles you need from the vocabulary, and add own ones that start with `x-`.
- **Add** modes for contrast, motion, density, brand or platform.
- **Tighten** the contrast to level AAA, or per pair of colours.
- **Rename** safely: mark a token as deprecated before a major version removes it.

The [extension model](spec/README.md#extension-model) names the place for each.

## 📖 Documentation

| I want to … | Read |
| --- | --- |
| find every document | [Specification](spec/README.md) |
| know what a design system defines | [Contents](spec/contents.md) |
| name a token or add a role | [Vocabulary](spec/vocabulary.md) |
| add dark, high contrast or a tenant accent | [Modes](spec/modes.md) |
| know which files products get | [Outputs](spec/outputs.md) |
| use the tokens in a product | [Products](spec/products.md) |
| understand checks and versions | [Checks](spec/checks.md) |
| move from another system's names | [Translation](docs/translation.md) |
| look up a command | [`ds.py`](docs/reference-tool.md) |
| look up a term | [Glossary][glossary] |

The tests contain a complete [example design system](tests/fixtures/example-co/).

## 🤝 Contribute

`scripts/check` is the gate and `scripts/build` rebuilds `dist/`, both in the Nix dev shell. Start
with [how to contribute][contributing] and [AGENTS.md](AGENTS.md).

`scripts/release` makes the release of the version in `VERSION`: `--dry-run` tries it, and only
`--publish` pushes the tag and publishes.

## 📜 Licence

Code and schemas: Apache-2.0. Specification, vocabulary and documentation: CC BY 4.0. The logo keeps
[its own terms](LICENSES/LicenseRef-OpenConventions-Brand.txt). Details: [`REUSE.toml`](REUSE.toml).

[open-conventions]: https://github.com/openconventions
[examples]: https://github.com/openconventions/examples
[brand-base]: https://github.com/openconventions/brand-base
[contributing]: https://github.com/openconventions/.github/blob/main/CONTRIBUTING.md
[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions
[glossary]: external/common/spec/glossary.md
