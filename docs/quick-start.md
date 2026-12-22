# 🚀 Quick start by hand

This page sets up a design system without an agent. With an agent, use the skill
[`adopt-open-conventions`][skill] of handbook-base instead; it runs the same commands.

## 📥 What you need

- A brand release in a [supported version](../spec/checks.md#supported-brand-releases).
- Python 3.11 or later with `jsonschema` 4.18 or later.
- Node.js 20.12 or later with npm, for the pinned token converter Terrazzo.
- [vendir](https://carvel.dev/vendir/), which vendors releases: it keeps an unchanged copy in your
  repository.

## 🧩 Your design system

1. Vendor the `dist/` folder of your brand release as `external/brand/` and that of a
   design-system-base tag as `external/design-system-base/`: entries in `vendir.yml`, then
   `vendir sync`. The skill's [design-system reference][skill-ds] has them.
2. Write a design system that checks and builds at once. The owner chooses the licence: an SPDX
   identifier, or `LicenseRef-<name>` for own terms. `--dark` adds a dark colour scheme from the
   brand's dark context; without it, the design system is light only. `--embedded` writes into
   `design/` of the one product that uses it. [What `init` writes](reference-tool.md#-init) is in
   the reference.

   ```sh
   python3 external/design-system-base/tools/ds.py init . --licence <id> --copyright "<year> <holder>"
   python3 external/design-system-base/tools/ds.py install .    # Terrazzo; the only step that needs network
   ```

3. Add the tokens the products need to `src/semantic.tokens.json` and the modes to `src/modes/`,
   replace the licence placeholder in `LICENSES/` and describe the release in `CHANGELOG.md`.
4. Check until it reports no error or warning; each finding says what to change. Then build the
   release into `dist/`:

   ```sh
   python3 external/design-system-base/tools/ds.py check .
   python3 external/design-system-base/tools/ds.py build .
   ```

## 📖 Read on

- [Vocabulary](../spec/vocabulary.md): the names of the tokens, and own names in `extensions.md`.
- [Products](../spec/products.md): how a product uses the release.
- [Versions](../spec/checks.md#versions): deprecated tokens, and a name map for a first migration.
- [`ds.py`](reference-tool.md): every command and option.

[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions
[skill-ds]: https://github.com/openconventions/handbook-base/blob/main/skills/adopt-open-conventions/references/design-system.md
