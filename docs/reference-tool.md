# The reference tool: ds.py

`tools/ds.py` is the reference tool of the design-system specification, shipped in every
release of design-system-base. This document describes how it behaves. What a design system, its
release and a conforming tool must do is in the [specification](../spec/README.md); another
implementation may differ wherever this document goes beyond it.

It needs Python 3.11 or later with `jsonschema` 4.18 or later, and Node.js 20.12 or later with npm
for Terrazzo, which the base pins in `package.json` and `package-lock.json`. Findings, `--json` and
the exit codes follow the [tooling contract](../external/common/spec/tooling.md) of common. The
findings model and its output, the WCAG contrast ratio (the same as `brand.py` computes),
`REUSE.toml`, SemVer and the comparison of a rebuild come from `oc_tools.py` of common, which ships
in `tools/` next to `ds.py` and `oc_release.py`.

## Command lines

```sh
python3 external/design-system-base/tools/ds.py init . --licence LicenseRef-Example-Co \
  --copyright "2026 Example Co"
python3 external/design-system-base/tools/ds.py install .
python3 external/design-system-base/tools/ds.py check .
python3 external/design-system-base/tools/ds.py build .
python3 external/design-system-base/tools/ds.py build . --check
python3 external/design-system-base/tools/ds.py build . --since ../previous-dist
python3 external/design-system-base/tools/ds.py build . --since names.json
```

Every command prints its findings as text lines for people (`<level>: <where>: <message>` and an
indented `hint:`), or with `--json` as one JSON object; the release ships the findings schema in
`schemas/common/v1/`. Files are written with LF line endings and the output is UTF-8 on every
platform; `ds.py` finds `npm` and `node` on `PATH` (also `npm.cmd` on Windows) and passes file URLs
to Terrazzo.

## install

`install` copies `package.json` and `package-lock.json` of the base into `.ds-tools/` of the design
system and runs `npm ci --ignore-scripts` there, so neither the vendored base nor a product's own
`package.json` is touched. It is the only step that needs network. `.ds-tools/` is git-ignored
(`install` writes a `.gitignore` into it). `ds.py` uses the Terrazzo next to the base or in
`.ds-tools/`, never one further up, and refuses a `.ds-tools/` whose package files differ from the
base's or whose Terrazzo packages have other versions than the pinned ones.

## init

`init` writes a minimal design system with the given `--licence` and `--copyright` on the vendored
brand release (`--brand`, by default `external/brand/`, or `../dist/brand/` with `--embedded`) that
`check` and `build` pass at once: the configuration, `VERSION` 0.1.0, a resolver with the sets
`brand`, `primitive` and `semantic` and the modifier `colorScheme` (`dark` only if the brand has a
dark context), semantic tokens in `.tokens.json` files
with the [required contents](../spec/contents.md#what-the-check-verifies) and their contrast pairs
(the colours read from the brand's roles, starter values for the rest, and starter colours of the
intents computed to reach 4.5 : 1 on the brand's backgrounds, each marked for the organisation to
change), `CHANGELOG.md` with an entry for `VERSION`, `extensions.md`, the licence texts in
`LICENSES/` (a placeholder for a text it does not ship, which `check` warns about), `REUSE.toml`,
`.gitignore`, `.gitattributes` (`* text=auto eol=lf`) and a section "Commands" in `AGENTS.md`
(written, or appended to one without it). It never replaces a file and refuses a folder that holds
more than `external/` (and, embedded, `brand/`, `VERSION` and `CHANGELOG.md`) unless `--force` adds
the missing files only.

## check and build

`check` verifies the vendored base against its manifest and runs every check of
[checks](../spec/checks.md); `build` runs them and writes the release with `manifest.json` and
`SHA256SUMS` into `--out`, by default into `dist/` next to `design-system.json` (separate) or
`dist/design-system/` of the product (embedded).

- `build --check` rebuilds in a temporary folder and fails if that folder differs.
- `build --since` compares with a previous release, a name map of a first migration or both
  ([versions](../spec/checks.md#versions)).
- `build` replaces only a missing or empty folder or an earlier release of the same name, and
  never one that is, contains or lies inside the sources, the brand release or the base.

## CSS

`ds.py` writes the rules of `css/tokens.css` with `:where()`, so they carry no specificity and a
product's own `:root` overrides win. Its selectors resolve the nearest ancestor exactly for up to
two nested values of the same modifier ([switching and nesting](../spec/modes.md#switching-and-nesting));
inside a third alternating level (light in dark in light), an element that sets only another
modifier keeps the values it inherits. It sets the CSS `color-scheme` only for the contexts `light`
and `dark`.
