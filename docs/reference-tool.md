# 🧰 The reference tool: ds.py

`tools/ds.py` is the reference tool of the design-system specification, shipped in every
release of design-system-base. This document describes how it behaves. What a design system, its
release and a conforming tool must do is in the [specification](../spec/README.md); another
implementation may differ wherever this document goes beyond it.

It needs Python 3.11 or later with `jsonschema` 4.18 or later, and Node.js 20.12 or later for
Terrazzo, which the base pins in `package.json` and `package-lock.json`, with npm to install it or
Nix to build it; it names what is missing and how to install it. Findings, `--json` and
the exit codes follow the [tooling contract](../external/common/spec/tooling.md) of common. The
findings model and its output, the WCAG contrast ratio (the same as `brand.py` computes),
`REUSE.toml`, SemVer and the comparison of a rebuild come from `oc_tools.py` of common, which ships
in `tools/` next to `ds.py` and `oc_release.py`; `ds_colour.py` there converts the colour spaces of
DTCG to sRGB as CSS Color 4 does.

## 💻 Command lines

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

## 🔧 Terrazzo

`ds.py` takes the pinned Terrazzo from the first of these places that has one, and refuses one
whose Terrazzo packages have other versions than the pinned ones:

1. the `node_modules` folder that the environment variable `DS_NODE_MODULES` names;
2. `node_modules/` next to the base, in its own repository;
3. `.ds-tools/node_modules/` of the design system, as `install` writes it.

A Terrazzo that cannot run, because a package is missing or because it has not finished after five
minutes, ends with exit code 2: it is no mistake in the token files.

### With Nix

`nix/terrazzo.nix` of the release builds the pinned packages from `package-lock.json` with
`importNpmLock.buildNodeModules` of nixpkgs: every package is a fixed-output download checked
against the hash in the lock file, so the build needs no `npm ci` and, once in the store, no
network. A separate design system that vendors the base into `external/design-system-base/` gives
its dev shell and `nix flake check` the same Terrazzo:

```nix
let
  terrazzo = import ./external/design-system-base/nix/terrazzo.nix { inherit pkgs; };
  python = pkgs.python3.withPackages (ps: [ ps.jsonschema ]);
in
{
  devShells.default = pkgs.mkShell {
    packages = [ python pkgs.nodejs ];
    DS_NODE_MODULES = "${terrazzo}/node_modules";
  };
  checks.design-system = pkgs.runCommand "design-system-check" {
    nativeBuildInputs = [ python pkgs.nodejs ];
    DS_NODE_MODULES = "${terrazzo}/node_modules";
  } ''
    cp -r ${./.} src && chmod -R u+w src && cd src
    python3 -B external/design-system-base/tools/ds.py check .
    python3 -B external/design-system-base/tools/ds.py build . --check
    touch $out
  '';
}
```

The dev shell of design-system-base sets `DS_NODE_MODULES` the same way.

## 📥 install

`install` copies `package.json` and `package-lock.json` of the base into `.ds-tools/` of the design
system and runs `npm ci --ignore-scripts` there, so neither the vendored base nor a product's own
`package.json` is touched. It is the only step that needs network. `.ds-tools/` is git-ignored
(`install` writes a `.gitignore` into it). `install` always starts with an empty folder, so nothing
of an earlier one stays, such as a `.npmrc`; it refuses a `.ds-tools` that is a symbolic link or in
Git.

`ds.py` uses the Terrazzo next to the base or in `.ds-tools/`, never one further up, and refuses a
`.ds-tools/` whose package files differ from the base's, whose Terrazzo packages have other
versions than the pinned ones, or that is in Git. Inside a repository `install`, `check` and `build`
ask Git for that and stop with exit code 2 when Git is missing or cannot answer, for example because
the folder belongs to another user. `ds.py` cannot check the code itself: in a design system you got
as a folder from someone else, delete `.ds-tools/` and run `install` before `check` or `build`.

## 🚀 init

`init` writes a minimal design system with the given `--licence` and `--copyright` on the vendored
brand release (`--brand`, by default `external/brand/`, or `../dist/brand/` with `--embedded`) that
`check` and `build` pass at once: the configuration, `VERSION` 0.1.0, a resolver with the sets
`brand`, `primitive` and `semantic` and the modifier `colorScheme` (light only; `--dark` adds the
brand's dark context, and without it `init` warns where the brand has one), semantic tokens in
`.tokens.json` files with the [core contents](../spec/contents.md#what-the-check-verifies) and their
contrast pairs (the colours read from the brand's roles, starter values for the rest, and starter
colours of the intents computed to reach 4.5 : 1 on the brand's backgrounds, each marked for the
organisation to change), `CHANGELOG.md` with an entry for `VERSION`, `extensions.md`, the licence
texts in `LICENSES/` (a placeholder for a text it does not ship, which `check` warns about),
`REUSE.toml`, `.gitignore`, `.gitattributes` (LF line endings, releases and licence texts as they
are) and a section "Commands" in `AGENTS.md` (written, or appended to one without it), and for a
separate design system `scripts/release`. `--release` is the name of the release
(`<owner>/<repository>`, by default with the brand's owner) and `--name` the display name. It never
replaces a file and refuses a folder that holds more than `.git`, `external/`, `vendir.yml` and
`vendir.lock.yml` (and, embedded, `brand/`, `VERSION` and `CHANGELOG.md`) unless `--force` adds
the missing files only. It writes nothing through a symbolic link: a linked file stays as it is, a
linked folder on the way stops it before it writes anything.

## ✅ check and build

`check` verifies the vendored base against its manifest and runs every check of
[checks](../spec/checks.md); `build` runs them and writes the release with `manifest.json` and
`SHA256SUMS` into `--out`, by default into `dist/` next to `design-system.json` (separate) or
`dist/design-system/` of the product (embedded).

- `build --check` rebuilds in a temporary folder and fails if that folder differs.
- `build --since` compares with a previous release, a name map of a first migration or both
  ([versions](../spec/checks.md#versions)). The previous release must match its manifest. It
  reports removed tokens, changed `$type`s, removed modifiers and contexts, a changed default
  context, removed files, a changed CSS prefix (read from `css/tokens.css` of both) and a changed
  name. A name mapped to `null` has no token any more; a missing line in the section Migration is a
  warning.
- `out` in `design-system.json` sets the folder that `build` writes to without `--out`, relative to
  `design-system.json` and inside the repository (the Git working tree, else the folder of
  `design-system.json` or the product); `--out` may name any folder. A product that
  ignores `dist/` in Git, as many JavaScript repositories do, either sets `out` (for example
  `"out": "dist/"`, giving `design/dist/`) or excludes the release from the rule (`!/dist/`,
  `!/dist/design-system/`).
- `build` replaces only a missing or empty folder or an earlier release of the same name, and never
  one that is, contains or lies inside the sources, the brand release or the base. It stops when
  the folder holds files that the earlier release does not list, and changes nothing before the new
  release is complete.
- `build` neither writes nor compares through a symbolic link in the repository.
- No source reaches the network: a `$ref` in a token file that does not start with `#` is refused
  before Terrazzo runs.

## 📦 scripts/release

A design system in a repository of its own makes its releases with `oc_publish.py` of common, which
this release ships in `tools/`: a clean tree, the check gate `scripts/check` (or the command after
`--gate`), the notes from `CHANGELOG.md`, a ZIP of `dist/` and the signed tag. `--dry-run` creates no
tag, only `--publish` pushes the tag and creates the GitHub release, and a second run completes one
that broke off. An existing design system copies these lines to `scripts/release`:

```sh
#!/bin/sh
cd "$(dirname "$0")/.." || exit 1
exec python3 -B external/design-system-base/tools/oc_publish.py . --title "Example Co design system" "$@"
```

## 🎨 CSS

`ds.py` writes the rules of `css/tokens.css` with `:where()`, so they carry no specificity and a
product's own `:root` overrides win. The first rule holds every token; after it, each group of
tokens that the same modifiers change has rules of its own with only these tokens, so a duration
that only `motion` changes is not repeated for every colour scheme and contrast, and a further
modifier adds little to the file. A value that would end its declaration early, such as a font name
with a quote, stops the build. The comments are the tokens' own `$description` and
`$deprecated`, once per token. Its selectors resolve the nearest ancestor exactly for up to
two nested values of the same modifier ([switching and nesting](../spec/modes.md#switching-and-nesting));
inside a third alternating level (light in dark in light), an element that sets only another
modifier which changes the same tokens keeps the values it inherits; tokens that this modifier does
not change are right at every level. It sets the CSS `color-scheme` only for the contexts `light` and
`dark`, together with the tokens that vary, so a design system none of whose tokens vary has only the
default one.
