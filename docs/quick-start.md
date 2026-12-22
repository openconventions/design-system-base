# 🚀 Quick start by hand

This page sets up a design system without an agent. With an agent, use the skill
[`adopt-open-conventions`][skill] of handbook-base instead; it runs the same commands.

## 📥 What you need

- A brand release built with [brand-base](https://github.com/openconventions/brand-base).
- Python 3.11 or later with `jsonschema` 4.18 or later, and Node.js 20.12 or later with npm for the
  pinned token converter Terrazzo. The Nix dev shell of design-system-base has all of them. Without
  Nix, for example on Debian or Ubuntu:

  ```sh
  sudo apt install nodejs npm python3-venv    # an older Node.js: take it from https://nodejs.org
  python3 -m venv ~/.venvs/design-system && . ~/.venvs/design-system/bin/activate
  pip install 'jsonschema>=4.18'
  ```

- Optionally [vendir](https://carvel.dev/vendir/), which keeps an unchanged copy of a release in
  your repository. Step 1 also shows the way without it.

## 🧩 Your design system

Run every command in the folder of your design system's repository. `vX.Y.Z` stands for the tag of
your brand and for the [release of design-system-base][releases] you take.

1. Vendor both releases into `external/`. With vendir, write `vendir.yml` and run `vendir sync`:

   ```yaml
   apiVersion: vendir.k14s.io/v1alpha1
   kind: Config
   directories:
     - path: external
       contents:
         - path: brand
           git:
             url: https://github.com/example-co/brand.git
             ref: vX.Y.Z
           includePaths:
             - dist/**/*
           newRootPath: dist
         - path: design-system-base
           git:
             url: https://github.com/openconventions/design-system-base.git
             ref: vX.Y.Z
           includePaths:
             - dist/**/*
           newRootPath: dist
   ```

   Without vendir, copy the folder `dist/` of each tag:

   ```sh
   git clone --depth 1 --branch vX.Y.Z https://github.com/example-co/brand.git ../brand
   git clone --depth 1 --branch vX.Y.Z https://github.com/openconventions/design-system-base.git ../design-system-base
   mkdir -p external && cp -R ../brand/dist external/brand
   cp -R ../design-system-base/dist external/design-system-base
   ```

   Either way, check the copies:

   ```sh
   python3 external/design-system-base/tools/oc_release.py verify external/brand external/design-system-base
   ```

2. Write a design system that checks and builds at once. The owner chooses the licence: an SPDX
   identifier, or `LicenseRef-<name>` for own terms. `--dark` adds a dark colour scheme from the
   brand's dark context; without it, the design system is light only. `--embedded` writes into
   `design/` of the one product that uses it. [What `init` writes](reference-tool.md#-init) is in
   the reference.

   ```sh
   python3 external/design-system-base/tools/ds.py init . --name "Example Co design system" \
     --release example-co/design-system --licence LicenseRef-Example-Co --copyright "2026 Example Co"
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
[releases]: https://github.com/openconventions/design-system-base/releases
