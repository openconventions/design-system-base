#!/usr/bin/env python3
"""The design-system pipeline of Open Conventions (spec/ of design-system-base).

    python3 tools/ds.py init <ds-dir> --licence <id> --copyright <holder> [--release …]
                             [--name …] [--brand <dir>] [--dark] [--embedded] [--force]
    python3 tools/ds.py install <ds-dir>
    python3 tools/ds.py check <ds-dir>
    python3 tools/ds.py build <ds-dir> [--out <dist>] [--check] [--since <previous dist>]
                              [--since <name map>.json]

Every command takes `--json` and prints its findings and exit code as spec/tooling.md of
common describes.

`init` writes a minimal design system on the vendored brand release that `check` and `build` pass
at once, and never replaces a file. `install` copies the base's package.json and
package-lock.json into <ds-dir>/.ds-tools/ and runs `npm ci` there, the only step that needs
network. `check` validates design-system.json, resolves
every permutation of the resolver with Terrazzo and checks token names, modifiers, colours,
contrast in every permutation, scales, the own names listed in extensions.md and the entry of
VERSION in CHANGELOG.md. `build` runs
the same checks and writes dist/ (json, css, ts, fonts, catalog, licences with REUSE.toml,
manifest.json, SHA256SUMS); with `--check` it rebuilds in a temporary folder and compares the
result with <dist> instead, and with `--since` it reports what breaks products since a previous
release without a major version, and tokens removed without an earlier deprecation; `--since` also takes a name map {old name: new
token} for a first migration, checked against the section Migration of CHANGELOG.md. Without `--out`, a separate design system is
built into dist/ next to design-system.json, an embedded one into dist/design-system/ of its
product.

Needs Python 3.11 or later with jsonschema 4.18 or later, Node.js 20.12 or later and the Terrazzo
packages pinned in the base's package-lock.json: installed next to the base (its own repository)
or by `install` in <ds-dir>/.ds-tools/ (spec/outputs.md, tools).
"""

import colorsys
import html
import itertools
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
BASE = TOOLS.parent
sys.dont_write_bytecode = True  # a vendored base must stay identical to its manifest
sys.path[:0] = [str(TOOLS), str(BASE / "external" / "common" / "tools")]
import ds_colour  # noqa: E402
import oc_publish  # noqa: E402
import oc_release  # noqa: E402
import oc_tools  # noqa: E402

try:
    from jsonschema import Draft202012Validator
    from jsonschema.exceptions import best_match
    from referencing import Registry, Resource  # a dependency of jsonschema 4.18 and later
except ImportError:  # main() reports it: the tool cannot run without it (exit code 2)
    Draft202012Validator = None

CONFIG = "design-system.json"
EXTENSIONS = "extensions.md"  # own names with a reason, next to design-system.json
EMBEDDED_DIR = "design"  # the folder of an embedded design system inside its product
STANDARD = "openconventions/design-system-base"
DS_TOOLS = ".ds-tools"  # the Terrazzo installation of a design system (`install`), git-ignored
# A node_modules folder with the pinned Terrazzo built elsewhere, such as by the Nix derivation of
# nix/terrazzo.nix; it comes before every other place (docs/reference-tool.md).
NODE_MODULES_ENV = "DS_NODE_MODULES"
# The release manifest schema of common: in dist/ of this base, else vendored in the repo.
MANIFEST_SCHEMAS = [
    BASE / "schemas" / "common" / "v1" / "manifest.schema.json",
    BASE / "external" / "common" / "schemas" / "v1" / "manifest.schema.json",
]
# A brand release is checked against the manifest schema of brand-base (spec/checks.md), which
# includes that of common: in dist/ of this base, else vendored in the repo.
BRAND_BASE = "openconventions/brand-base"
BRAND_MANIFEST_SCHEMAS = [
    BASE / "schemas" / "brand-base" / "v1" / "manifest.schema.json",
    BASE / "external" / "brand-base" / "schemas" / "v1" / "manifest.schema.json",
]
# The minor version of brand-base whose manifest schema this release ships. A brand built with a newer one
# is a warning, with a newer major version an error (spec/checks.md).
BRAND_BASE_KNOWN = (0, 5)
SEMVER = oc_release.SEMVER  # Semantic Versioning without leading zeros, shared by every base; used with fullmatch
SEGMENT = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
THRESHOLDS = {
    "AA": {"text": 4.5, "large-text": 3.0, "non-text": 3.0},
    "AAA": {"text": 7.0, "large-text": 4.5, "non-text": 3.0},
}
# System settings per modifier context (spec/modes.md); the default context needs none.
MEDIA = {
    ("colorScheme", "light"): "(prefers-color-scheme: light)",
    ("colorScheme", "dark"): "(prefers-color-scheme: dark)",
    ("contrast", "high"): "(prefers-contrast: more)",
    ("motion", "reduced"): "(prefers-reduced-motion: reduce)",
}
# Every output this pipeline builds and the file it writes; the `outputs` of the configuration
# schema are exactly these (spec/outputs.md).
OUTPUTS = {
    "json": "json/tokens.json",
    "contrast": "json/contrast.json",
    "css": "css/tokens.css",
    "ts": "ts/tokens.ts",
    "catalog": "catalog/index.html",
}
SCHEMES = {"light", "dark"}  # contexts of colorScheme that set the CSS color-scheme
# Scales whose values must not decrease (or, for the type ladder, not increase) in this order.
LADDERS = [
    ("text", ["display", "title-1", "title-2", "title-3", "body", "body-small"], -1),
    ("duration", ["instant", "fast", "base", "slow"], 1),
    ("size", ["control-small", "control-medium", "control-large"], 1),
    ("size", ["icon-small", "icon-medium", "icon-large"], 1),
]
REM = 16  # px per rem for flat values
# Core contents a web product relies on: without them its focus ring or the page's base colours
# vanish (WCAG 2.4.7), so they are errors when the release has the css output (spec/contents.md).
WEB_ESSENTIAL = ("surface.default", "content.default", "border.focus", "focus.width")
# The contrast pairs behind them, (foreground, background, kind): the page's text and its focus ring.
WEB_PAIRS = [("content.default", "surface.default", "text"), ("border.focus", "surface.default", "non-text")]
# The core contents of spec/contents.md that the semantic tokens show: a token, or a group
# (`<name>.*`) with at least one token, what the specification asks for and an example name.
REQUIRED = [
    ("surface.default", "the colour role for surfaces", None),
    ("content.default", "the colour role for content", None),
    ("border.default", "the colour role for borders", None),
    ("action.*", "the colour role for actions", "action.default"),
    ("brand.*", "the colour role for the brand", "brand.default"),
    ("info.*", "the colour of the intent info", "info.text"),
    ("success.*", "the colour of the intent success", "success.text"),
    ("warning.*", "the colour of the intent warning", "warning.text"),
    ("danger.*", "the colour of the intent danger", "danger.text"),
    ("border.focus", "the focus colour", None),
    ("font.body", "a type family", None),
    ("text.body", "a text style of the role scale, with its weight and line height", None),
    ("space.*", "the spacing scale", "space.1"),
    ("size.target-min", "the minimum target size", None),
    ("radius.*", "the radii", "radius.control"),
    ("border.width", "the border width", None),
    ("focus.width", "the focus width", None),
    ("focus.offset", "the focus offset", None),
    ("duration.*", "the motion durations", "duration.base"),
    ("easing.*", "the motion easings", "easing.standard"),
]


LEVELS = oc_tools.LEVELS

# The folder a command works on: paths in findings are shown relative to it where possible.
_TARGET = None


def shown(path):
    """A path as findings show it: relative to the target folder (or to the product of an
    embedded design system, with ../) where possible, else as it is."""
    path = Path(path)
    if _TARGET is None or not path.is_absolute():
        return str(path)
    roots = [(_TARGET, ".")] + ([(_TARGET.parent, "..")] if _TARGET.name == EMBEDDED_DIR else [])
    for root, prefix in roots:
        if path.is_relative_to(root):
            relative = path.relative_to(root).as_posix()
            return relative if prefix == "." and relative != "." else (
                prefix if relative == "." else f"{prefix}/{relative}")
    return str(path)


class Finding(oc_tools.Finding):
    """One finding of the shared findings model of common (spec/tooling.md): `<where>: <message>`
    as a string, with where, message, hint and level, as_text() and as_json(). A path as `where`
    is shown relative to the target folder where possible."""

    def __new__(cls, where, message, hint=None, level="error"):
        if isinstance(where, Path) or os.path.isabs(str(where)):
            where = shown(where)
        return super().__new__(cls, where, message, hint, level)


def as_finding(problem):
    """A finding from a plain text `<where>: <message>`, as the release library writes them."""
    if isinstance(problem, Finding):
        return problem
    where, _, message = str(problem).partition(": ")
    return Finding(where, message) if message else Finding("ds.py", problem)


def hinted(problems, hint):
    """The problems as findings, each without a hint of its own given `hint`."""
    found = [as_finding(p) for p in problems]
    return [p if p.hint else Finding(p.where, p.message, hint, p.level) for p in found]


def located(where, problems):
    """The problems of a release or file at `where`: each keeps its own place (such as a file of
    the release) at the start of its message, and its hint and level."""
    found = [as_finding(p) for p in problems]
    return [Finding(where, p.message if p.where in ("ds.py", "resolver") else str(p), p.hint,
                    p.level) for p in found]


class Failure(Exception):
    """A list of problems that stops the pipeline: exit code 1 for findings an adopter fixes, 2
    when the tool could not run (no Terrazzo, Node.js or npm, an unreadable configuration, a base
    that differs from its manifest)."""

    def __init__(self, problems, code=1):
        self.problems = [as_finding(p) for p in problems]
        super().__init__("\n".join(self.problems))
        self.code = code


# Warnings and notes of a run: printed at once (text output) or collected for --json by main().
_COLLECTED = None


def notify(finding):
    """Reports a warning or note: collected for --json, else printed to stderr at once."""
    if _COLLECTED is not None:
        _COLLECTED.append(finding)
    else:
        print(finding.as_text(), file=sys.stderr)


read_json = oc_tools.read_json
write = oc_tools.write_text  # UTF-8 with \\n line endings on every platform, so builds are byte-identical


def dumps(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def program(name):
    """The full path of a program on PATH (npm.cmd on Windows, which subprocess finds only so), or None.
    Relative entries of PATH, and on Windows the current folder, do not count: a program there could
    come with the repository."""
    folders = [p for p in os.environ.get("PATH", os.defpath).split(os.pathsep) if os.path.isabs(p)]
    found = shutil.which(name, path=os.pathsep.join(folders))
    return found if found and os.path.isabs(found) else None


def passes_link(path):
    """Whether a symbolic link is on the way to a path, the path itself included."""
    return os.path.normpath(path) != os.path.realpath(path)


def foreign_file(root, path):
    """Why a file of the design system may not be read, or None: a symbolic link or a path out of its
    repository could bring any file of the computer into the release or into a message."""
    if passes_link(path):
        return "passes a symbolic link"
    return None if Path(os.path.normpath(path)).is_relative_to(root) else "lies outside the repository"


def label(input):
    return ", ".join(f"{k}={v}" for k, v in input.items()) or "default"


# --- configuration and Terrazzo ----------------------------------------------------------------


CONFIG_HINTS = {  # a hint per field of design-system.json that fails its schema
    "release": "set release to the release name <owner>/<repository>, such as example-co/design-system",
    "name": "set name to the display name, such as Example Co design system",
    "licence": "set licence to one SPDX licence identifier or LicenseRef-… (no expression), with "
               "its text in LICENSES/",
    "copyright": "set copyright to one non-blank line such as 2026 Example Co, or a list of such "
                 "lines",
    "placement": "set placement to separate or embedded",
    "cssPrefix": "set cssPrefix to lower-case ASCII letters and digits, such as ds",
    "brand": "set brand to the path of the vendored brand release, such as external/brand/",
    "resolver": "set resolver to the path of the resolver file, ending in .resolver.json",
    "contrast": "list contrast pairs as {\"foreground\": <token>, \"background\": <token>} with "
                "an optional kind (text, large-text, non-text), over and an own minimum ratio "
                "(1 … 21)",
    "systemSettings": "map an own modifier context to a media condition: features joined by and, or by "
                      "or, such as {\"platform\": {\"touch\": \"(pointer: coarse) or (width < 40rem)\"}}",
    "outputs": "list json, contrast and at least one platform output (css or ts) in outputs, "
               f"from the outputs this pipeline builds: {', '.join(OUTPUTS)}",
}


def config_finding(error):
    """A schema error of design-system.json as a finding with the hint of its field."""
    path = "/".join(map(str, error.absolute_path))
    field = path.split("/")[0] if path else None
    if field is None and error.validator == "required":
        field = next((f for f in CONFIG_HINTS if repr(f) in error.message), None)
    hint = CONFIG_HINTS.get(field)
    if field is None and error.validator == "additionalProperties":
        hint = "remove the field: design-system.json takes only the fields of its schema"
    return Finding(f"{CONFIG}{'#/' + path if path else ''}", error.message,
                   hint or "change design-system.json to match schemas/v1/config.schema.json")


RELEASE_NAME = re.compile(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)+")  # as in the schema


def old_names(config):
    """One finding for the field names of releases before 0.5.0, with the lines to write instead."""
    name, prefix, new = config.get("name"), config.get("prefix"), {}
    if "release" not in config and isinstance(name, str) and RELEASE_NAME.fullmatch(name):
        new["name"] = ("release", name)
    if "title" in config:
        new["title"] = ("name", config["title"])
    if "prefix" in config:
        new["prefix"] = ("cssPrefix", prefix.get("css", "ds") if isinstance(prefix, dict) else prefix)
    if not new:
        return []
    lines = ", ".join(f'"{field}": {json.dumps(value, ensure_ascii=False)}' for field, value in new.values())
    return [Finding(CONFIG, f"{' and '.join(new)}: old field names, from before 0.5.0", f"write {lines} "
                    f"instead of {' and '.join(new)}")]


OWN_FILE = "put the file itself there: the pipeline reads only files of the repository"


def load_config(ds_dir):
    path = ds_dir / CONFIG
    if path.is_symlink():
        raise Failure([Finding(CONFIG, "is a symbolic link", OWN_FILE)])
    try:
        config = read_json(path)
    except OSError as error:
        raise Failure([Finding(path, str(error), f"run `ds.py init {ds_dir}` to start a design "
                               f"system, or pass the folder that holds {CONFIG}")], code=2)
    except ValueError as error:
        raise Failure([Finding(CONFIG, str(error), f"fix the JSON syntax of {CONFIG} at the "
                               "position named")])
    schema = read_json(BASE / "schemas" / "v1" / "config.schema.json")
    problems = old_names(config) if isinstance(config, dict) else []
    problems = problems or [config_finding(e) for e in Draft202012Validator(schema).iter_errors(config)]
    if problems:
        raise Failure(problems)
    return config


def check_base():
    """A vendored release of this base must match its manifest before it is trusted."""
    if (BASE / oc_release.MANIFEST).is_file():
        problems = oc_release.verify(BASE)
        if problems:
            raise Failure(hinted(located(BASE, problems),
                                 "vendor the base release again unchanged (the dist/ of a tag of "
                                 "design-system-base)"), code=2)


def pinned():
    """Exact versions of every Terrazzo package in the base's package-lock.json."""
    packages = read_json(BASE / "package-lock.json")["packages"]
    return {
        key.removeprefix("node_modules/"): meta["version"]
        for key, meta in sorted(packages.items())
        if re.fullmatch(r"node_modules/@terrazzo/[^/]+", key)
    }


def check_modules(modules):
    """Problems of a node_modules folder against the pinned Terrazzo versions."""
    problems = []
    for package, version in pinned().items():
        meta = modules / package / "package.json"
        found = read_json(meta)["version"] if meta.is_file() else "missing"
        if found != version:
            problems.append(Finding(modules, f"{package} is {found}, the base pins {version}",
                                    "run `ds.py install <ds-dir>` again"))
    return problems


def work_tree(folder):
    """The root of the Git working tree a folder lies in, or None. It has a .git with a HEAD, or a .git
    file that names it, as in a linked working tree or a submodule."""
    return next((parent for parent in (folder, *folder.parents)
                 if (parent / ".git").is_file() or (parent / ".git" / "HEAD").is_file()), None)


# Variables that make Git look elsewhere, read a pathspec in another way or write its answer to a file; a
# Git hook sets some of them.
GIT_ELSEWHERE = re.compile(r"GIT_(DIR|WORK_TREE|COMMON_DIR|INDEX_FILE|OBJECT_DIRECTORY|PREFIX|\w+_PATHSPECS|REDIRECT_\w+)")


def tracked(folder, name):
    """Whether Git tracks a file below name in folder, in any case of its letters; False outside a
    repository. When Git cannot say so inside one, the tool stops instead of trusting the folder."""
    if not folder.is_dir() or work_tree(folder) is None:
        return False
    git = program("git")
    if git is None:
        raise Failure([Finding("git", f"not found; it must say whether {name} came with a commit",
                               "install Git, or set DS_NODE_MODULES to a node_modules with the pinned "
                               "Terrazzo")], code=2)
    environment = {k: v for k, v in os.environ.items() if not GIT_ELSEWHERE.fullmatch(k)}
    done = subprocess.run([git, "-c", "core.fsmonitor=false", "-C", str(folder), "ls-files", "--", f":(icase){name}"],
                          capture_output=True, stdin=subprocess.DEVNULL, env=environment)
    if done.returncode:
        raise Failure([Finding("git", f"cannot say whether {name} came with a commit: "
                               + done.stderr.decode("utf-8", "replace").strip(),
                               "make `git ls-files` work in the repository, for example by giving its folder "
                               "to the user who runs the tool")], code=2)
    return bool(done.stdout.strip())


def refuse_tracked(ds_dir):
    """Node.js would run code that came with a commit, not from the registry; and `install` must not
    replace files of the repository."""
    if tracked(ds_dir, DS_TOOLS):
        raise Failure([Finding(DS_TOOLS, "is in Git; its code must come from `install`, never from a commit",
                               f"run `git rm -r --cached {DS_TOOLS}`, delete the folder and run "
                               f"`ds.py install {ds_dir}` again")], code=2)


def node_modules(ds_dir):
    """The node_modules with the pinned Terrazzo: the folder that DS_NODE_MODULES names, else next
    to this base (its own repository), else in <ds-dir>/.ds-tools/ as `install` wrote it. Never
    searched above the design system."""
    if os.environ.get(NODE_MODULES_ENV):
        modules = Path(os.environ[NODE_MODULES_ENV])
        again = (f"build the node_modules of {NODE_MODULES_ENV} again from the package-lock.json of "
                 "this base (nix/terrazzo.nix), or unset it")
        if not (modules / "@terrazzo" / "cli" / "package.json").is_file():
            raise Failure([Finding(NODE_MODULES_ENV, f"{modules} holds no Terrazzo", again)], code=2)
    elif (BASE / "node_modules" / "@terrazzo" / "cli" / "package.json").is_file():
        modules, again = BASE / "node_modules", f"run `npm ci --ignore-scripts` in {BASE} again"
    else:
        again = f"run `ds.py install {ds_dir}` again"
        tools = ds_dir / DS_TOOLS
        if not (tools / "node_modules" / "@terrazzo" / "cli" / "package.json").is_file():
            raise Failure([Finding(DS_TOOLS, "Terrazzo not installed",
                                   f"run `ds.py install {ds_dir}` (needs network once)")], code=2)
        refuse_tracked(ds_dir)
        for name in ("package.json", "package-lock.json"):
            copy = tools / name
            if not copy.is_file() or copy.read_bytes() != (BASE / name).read_bytes():
                raise Failure([Finding(copy, f"differs from the base's {name}", again)],
                              code=2)
        modules = tools / "node_modules"
    problems = check_modules(modules)
    if problems:
        raise Failure(hinted(problems, again) + [Finding(modules, again, level="note")],
                      code=2)
    return modules


NODE_HINT = ("enter the dev shell, or install Node.js 20.12 or later, which Terrazzo needs (nodejs.org, or "
             "`apt install nodejs npm` where that is new enough)")


def install(ds_dir):
    """Copies the base's package files into a new <ds-dir>/.ds-tools/ and runs `npm ci` there. Nothing
    of an earlier folder stays: a link in it would lead out of the repository, and npm would read a
    .npmrc."""
    check_base()
    tools = ds_dir / DS_TOOLS
    if tools.is_symlink():
        raise Failure([Finding(DS_TOOLS, "is a symbolic link; `install` would write to the folder it names",
                               f"delete the link and run `ds.py install {ds_dir}` again")], code=2)
    refuse_tracked(ds_dir)
    npm = program("npm")
    if npm is None:
        raise Failure([Finding("npm", "not found", f"{NODE_HINT}, with npm")], code=2)
    if tools.exists():
        shutil.rmtree(tools)
    tools.mkdir(parents=True)
    write(tools / ".gitignore", "# Written by ds.py install; the installation stays out of Git.\n*\n")
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(BASE / name, tools / name)
    # The packages are devDependencies, which NODE_ENV=production leaves out; and a product whose
    # `workspaces` name this folder must not become the project that npm installs.
    command = ["npm", "ci", "--ignore-scripts", "--include=dev", "--workspaces=false", "--no-audit", "--no-fund"]
    # With --json, stdout carries only the findings: npm's output goes into a failure's message.
    quiet = ({"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace"}
             if _COLLECTED is not None else {})
    run = subprocess.run([npm, *command[1:]], cwd=tools, check=False, **quiet)
    if run.returncode:
        output = ((run.stdout or "") + (run.stderr or "")).strip()[-2000:]
        raise Failure([Finding(tools, f"`{' '.join(command)}` failed" + (f": {output}" if output
                                                                         else ""),
                               "check the network connection and run `ds.py install` again")], code=2)
    problems = check_modules(tools / "node_modules")
    if problems:
        raise Failure(problems, code=2)
    return tools


def entry(modules, package, subpath="."):
    """File URL of a package export, for import from a configuration outside the package's tree."""
    meta = read_json(modules / package / "package.json")
    exports = meta.get("exports", {})
    exports = {".": exports} if isinstance(exports, str) else exports
    target = exports.get(subpath) or (meta.get("main") if subpath == "." else None)
    if isinstance(target, dict):
        target = target.get("import") or target.get("default")
    return (modules / package / target).resolve().as_uri()


TERRAZZO_TIMEOUT = 300  # seconds; a run takes a few, and a hanging one must not block CI
# What Node.js writes when the installation is broken, not the token files.
BROKEN_MODULES = re.compile(r"ERR_MODULE_NOT_FOUND|MODULE_NOT_FOUND|Cannot find (?:package|module) ")


def terrazzo(modules, workdir, resolver, imports, plugins):
    """Writes a Terrazzo configuration into workdir, runs `tz build` and returns the output dir."""
    out = workdir / "out"
    lines = [f"import {names} from {json.dumps(url)};" for names, url in imports]
    # File URLs, not paths: Terrazzo reads both with `new URL(…)`, which takes the drive letter of
    # a Windows path (C:\…) for a URL scheme.
    lines.append(
        "export default "
        + f"{{ tokens: [{json.dumps(resolver.resolve().as_uri())}], "
        + f"outDir: {json.dumps(out.resolve().as_uri() + '/')}, plugins: [{plugins}] }};"
    )
    config = workdir / "terrazzo.config.mjs"
    write(config, "\n".join(lines) + "\n")
    cli = modules / "@terrazzo" / "cli" / "bin" / "cli.js"
    node = program("node")
    if node is None:
        raise Failure([Finding("node", "not found", NODE_HINT)], code=2)
    try:
        run = subprocess.run(
            [node, str(cli), "build", "--config", str(config)],
            cwd=workdir, capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=False, timeout=TERRAZZO_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise Failure([Finding("Terrazzo", f"did not finish within {TERRAZZO_TIMEOUT} seconds and was "
                               "stopped", "run the command again; if it hangs again, reduce the "
                               "modifiers and contexts of the resolver, whose permutations multiply")], code=2)
    if run.returncode:
        output = (run.stdout + run.stderr).strip()
        if run.returncode < 0 or BROKEN_MODULES.search(output):  # ended by a signal, or not complete
            raise Failure([Finding("Terrazzo", f"cannot run: {output or f'signal {-run.returncode}'}",
                                   "install the pinned Terrazzo again: run `ds.py install`, or build the "
                                   f"folder of {NODE_MODULES_ENV} again")], code=2)
        raise Failure([Finding(resolver.name, f"Terrazzo failed: {output}", "fix the token file "
                               "or reference Terrazzo names: every source must be DTCG 2025.10 "
                               "and every reference must resolve")])
    if run.stderr.strip():  # warnings of a successful run
        notify(Finding("Terrazzo", run.stderr.strip(), level="warning"))
    return out


def resolver_path(ds_dir, config):
    """The resolver file of the configuration, which must be a file of the repository."""
    path = ds_dir / config["resolver"]
    problem = foreign_file(boundary(ds_dir, config), path)
    if problem:
        raise Failure([Finding(CONFIG, f"resolver {config['resolver']} {problem}", OWN_FILE)])
    return path.resolve()


def resolve(ds_dir, config, modules, workdir):
    """Every permutation's semantic tokens, resolved by Terrazzo (tools/terrazzo.mjs)."""
    resolver = resolver_path(ds_dir, config)
    imports = [("{ resolvedPlugin }", (TOOLS / "terrazzo.mjs").as_uri())]
    out = terrazzo(modules, workdir / "resolve", resolver, imports, "resolvedPlugin()")
    return read_json(out / "resolved.json")


# --- checks -------------------------------------------------------------------------------------


def role_pattern(entry):
    return re.compile("^" + re.escape(entry).replace(r"\*", r"[^.]+") + "$")


def name_problems(token_id, vocabulary):
    """Problems of one semantic token name against vocabulary/v1.json (spec/vocabulary.md)."""
    own, excluded = vocabulary["ownPrefix"], set(vocabulary["excluded"])
    parts = token_id.split(".")
    bad = [p for p in parts if p in excluded or p.removeprefix("on-") in excluded]
    if bad:
        return [Finding(token_id, f"uses the excluded name {bad[0]!r} (spec/vocabulary.md)",
                        f"rename {token_id}: brand is the identity colour, action the colour of "
                        "controls, danger an error or a destructive action; or use an own name "
                        "x-… listed in extensions.md")]
    odd = [p for p in parts if not SEGMENT.fullmatch(p)]
    if odd:
        return [Finding(token_id, f"{odd[0]!r} is not lower-case ASCII letters, digits and hyphens",
                        f"rename the segment {odd[0]!r} of {token_id} to lower-case ASCII letters, "
                        "digits and hyphens")]
    category, rest = parts[0], parts[1:]
    if category.startswith(own):
        return []
    known = category in vocabulary["groups"] or category in vocabulary["intents"]
    if known and any(p.startswith(own) for p in rest):  # an own role, variant or state
        index = next(i for i, p in enumerate(rest) if p.startswith(own))
        prefix, tail = rest[:index], rest[index + 1 :]
        if not prefix:  # an own role: <category>.x-<role>[.x-<variant>][.<state>]
            ok = (len(tail) <= 2 and all(p.startswith(own) for p in tail[:1] if len(tail) == 2)
                  and all(p in vocabulary["states"] or p.startswith(own) for p in tail[-1:]))
            return [] if ok else [Finding(
                token_id, f"an own role takes [.{own}<variant>][.<state>]",
                f"rename {token_id} to <category>.{own}<role>[.{own}<variant>][.<state>], such as "
                f"surface.{own}glass.hover")]
        # An own variant or state after a known role (or intent emphasis), followed at most by a
        # state or another own name: surface.raised.x-glass.hover, action.default.x-dragged. A role may
        # share its name with a state, such as border.focus.x-on-action.
        tail_ok = len(tail) <= 1 and all(p in vocabulary["states"] or p.startswith(own) for p in tail)
        is_role = any(role_pattern(e).match(".".join(prefix))
                      for e in vocabulary["groups"].get(category, []))
        if (tail_ok and (is_role or prefix[-1] not in vocabulary["states"])
                and not name_problems(".".join([category, *prefix]), vocabulary)):
            return []
    if category in vocabulary["groups"]:
        role = ".".join(rest)
        if rest[-1:] and rest[-1] in vocabulary["states"]:  # <category>.<role>[.<variant>].<state>
            role = ".".join(rest[:-1]) or role
        if any(role_pattern(e).match(role) for e in vocabulary["groups"][category]):
            return []
        head, _, last = role.rpartition(".")
        if head and last.startswith(own) and any(  # an own step of a fixed scale: font.weight.x-black
                e.rpartition(".")[0] == head for e in vocabulary["groups"][category]):
            return []
        allowed = ", ".join(vocabulary["groups"][category])
        return [Finding(token_id, f"{role!r} is not a role of {category!r} ({allowed}) nor own "
                        f"({own}…)", f"rename {token_id} to a role of {category} ({allowed}), or "
                        f"to an own role such as {category}.{own}{rest[0]} listed in "
                        f"{EXTENSIONS}")]
    if category in vocabulary["intents"]:
        order = [vocabulary["emphasis"], vocabulary["variants"], vocabulary["states"]]
        position = 0
        for part in rest:
            while position < len(order) and part not in order[position]:
                position += 1
            if position == len(order):
                break
            position += 1
        else:
            if rest:
                return []
        return [Finding(token_id, f"an intent takes [emphasis][.text][.state], e.g. "
                        f"{category}.hover", f"rename {token_id} to {category}.<subtle|default|"
                        f"strong>[.text][.<state>], such as {category}.default or {category}.text")]
    return [Finding(token_id, f"unknown category {category!r} (not in the vocabulary, not {own}…)",
                    f"move {token_id} into a category of the vocabulary (spec/vocabulary.md), or "
                    f"rename the category to {own}{category} and list it in {EXTENSIONS}")]


def deprecated_names(ids, vocabulary):
    """Warnings for tokens that use a name the vocabulary deprecates (`deprecated`: {name:
    replacement}): the name itself or the name followed by a variant or state."""
    return [Finding(token_id, f"uses the deprecated name {name}", f"rename {token_id} to "
                    f"{replacement}{token_id[len(name):]}; the next major version of the "
                    "vocabulary removes the name", level="warning")
            for token_id in ids
            for name, replacement in sorted(vocabulary.get("deprecated", {}).items())
            if token_id == name or token_id.startswith(name + ".")]


def deprecations(resolved):
    """The tokens an organisation marks with `$deprecated`, as {token: explanation} (the
    `$deprecated` text on one line, "" for `true`), from every permutation."""
    found = {}
    for permutation in resolved["permutations"]:
        for token_id, token in permutation["tokens"].items():
            if token.get("$deprecated"):
                note = token["$deprecated"]
                note = " ".join(note.split()) if isinstance(note, str) else ""
                found.setdefault(token_id, note)
    return {i: n.replace("*/", "* /") for i, n in sorted(found.items())}


def modifier_problems(modifiers, sets, vocabulary):
    own = vocabulary["ownPrefix"]
    problems = [] if "semantic" in sets else [Finding(
        "resolver", "no set named 'semantic' (spec/modes.md)", "add a set named semantic with the "
        "semantic tokens to the resolver and to its resolutionOrder")]
    for name, modifier in modifiers.items():
        known = vocabulary["modifiers"].get(name)
        if known is None and not name.startswith(own):
            problems.append(Finding("resolver", f"modifier {name!r} is neither reserved nor own "
                                    f"({own}…)", f"rename the modifier to {own}{name} and list it "
                                    f"in {EXTENSIONS}, or use a reserved one "
                                    f"({', '.join(vocabulary['modifiers'])})"))
        for context in modifier["contexts"]:
            if known and "*" not in known and context not in known and not context.startswith(own):
                problems.append(Finding("resolver", f"{name} context {context!r} is not one of "
                                        f"{known}", f"rename the context to one of {known}, or to "
                                        f"{own}{context} and list it in {EXTENSIONS}"))
        if modifier["default"] not in modifier["contexts"]:
            problems.append(Finding("resolver", f"modifier {name!r} needs a default context",
                                    f"set the default of modifier {name} to one of its contexts"))
    return problems


def system_settings(config):
    """The system setting per (modifier, context): the fixed ones of spec/modes.md plus the own
    ones of design-system.json (`systemSettings`)."""
    own = {(m, c): query for m, contexts in config.get("systemSettings", {}).items()
           for c, query in contexts.items()}
    return {**MEDIA, **own}


def settings_of(config, modifiers):
    """The system setting of every modifier context that follows one, fixed or own, as
    {modifier: {context: media condition}} (json/tokens.json), for platforms without CSS."""
    media = system_settings(config)
    found = {name: {c: media[name, c] for c in modifier["contexts"] if (name, c) in media}
             for name, modifier in modifiers.items()}
    return {name: contexts for name, contexts in found.items() if contexts}


def system_setting_problems(config, modifiers, vocabulary):
    """An own system setting maps an own modifier's context, or an own context of a reserved
    modifier, to a media condition; it never replaces a fixed one or the default context, and no
    condition switches two contexts, so none competes silently with another."""
    own, problems = vocabulary["ownPrefix"], []
    taken = {query: f"{m}={c}" for (m, c), query in MEDIA.items()}
    for name, contexts in config.get("systemSettings", {}).items():
        for context, query in contexts.items():
            at = f"{CONFIG}#/systemSettings/{name}/{context}"
            problem = lambda message, hint: Finding(at, message, hint)
            if query in taken:
                problems.append(problem(f"{query} already switches {taken[query]}",
                                      f"choose another media condition for {name}={context}: one "
                                      "condition switches only one context"))
            taken.setdefault(query, f"{name}={context}")
            if name not in modifiers or context not in modifiers[name]["contexts"]:
                problems.append(problem("no such modifier context in the resolver",
                                      f"add the context {context} to modifier {name} in the "
                                      "resolver, or remove it from systemSettings"))
            elif not (name.startswith(own) or context.startswith(own) or name == "platform"):
                problems.append(problem(f"only an own modifier, an own context ({own}…) or a "
                                      "context of platform takes an own system setting",
                                      f"remove {name}={context} from systemSettings: the fixed "
                                      "system settings of spec/modes.md apply on their own"))
            elif context == modifiers[name]["default"]:
                problems.append(problem("the default context needs no system setting",
                                      f"remove {name}={context} from systemSettings"))
    return problems


ENTRY = re.compile(r"[-*+] +`?([xX]-[^`:\s]*)`?(.*)")


def read_extensions(ds_dir):
    """The own names listed in extensions.md as {name: reason}, and the problems of the list.
    An entry is a list item `- x-name: reason` (the name may be in backticks); the reason may
    start or continue on the indented lines below it; other lines are free text."""
    path = ds_dir / EXTENSIONS
    if not path.is_file():
        return {}, []
    entries, entry = [], None  # [number, name, reason or None without a colon]
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        match = ENTRY.fullmatch(line.strip())
        if match:
            rest = match[2].strip()
            entry = [number, match[1], rest.removeprefix(":").strip() if rest.startswith(":") else None]
            entries.append(entry)
        elif entry and line[:1].isspace() and line.strip():
            if entry[2] is not None:  # a continuation of the reason
                entry[2] = f"{entry[2]} {line.strip()}".strip()
        else:
            entry = None  # a blank or unindented line ends the entry
    listed, problems = {}, []
    for number, name, reason in entries:
        problem = lambda message, hint: Finding(f"{EXTENSIONS}:{number}", f"{name}: {message}", hint)
        if not SEGMENT.fullmatch(name):
            problems.append(problem("not an own name (lower-case ASCII letters, digits, hyphens)",
                                  f"write {name} in lower-case ASCII letters, digits and hyphens"))
        elif name in listed:
            problems.append(problem("listed twice", f"keep one entry for {name} in {EXTENSIONS}"))
        elif not reason:
            problems.append(problem(f"needs a reason (`- {name}: why the vocabulary does not "
                                  "cover it`)", f"add `: <reason>` after {name} in {EXTENSIONS}"))
        listed.setdefault(name, reason or "")
    return listed, problems


def own_names(ids, modifiers, own):
    """Every own name the semantic tokens and the resolver use, with the first place found:
    roles, variants, states and scale steps (also the fill of `content.on-x-…`), own modifiers
    and own contexts."""
    used = {}
    for token_id in ids:
        for part in token_id.split("."):
            part = part.removeprefix("on-")
            if part.startswith(own):
                used.setdefault(part, token_id)
    for name, modifier in modifiers.items():
        if name.startswith(own):
            used.setdefault(name, f"modifier {name}")
        for context in modifier["contexts"]:
            if context.startswith(own):
                used.setdefault(context, f"modifier {name} context {context}")
    return used


def extension_problems(ds_dir, ids, modifiers, vocabulary):
    """Every own name used should be listed with a reason in extensions.md (spec/vocabulary.md);
    an own name without one, a broken entry and a listed name nobody uses are warnings. Returns
    (findings of the list, unused names), both warnings."""
    listed, problems = read_extensions(ds_dir)
    problems = [Finding(f.where, f.message, f.hint, level="warning") for f in problems]
    used = own_names(ids, modifiers, vocabulary["ownPrefix"])
    problems += [Finding(where, f"the own name {name!r} is not listed with a reason in "
                         f"{EXTENSIONS}", f"add `- {name}: <why the vocabulary does not cover "
                         f"it>` to {EXTENSIONS}", level="warning")
                 for name, where in sorted(used.items()) if name not in listed]
    warnings = [Finding(EXTENSIONS, f"{name} is listed but not used", f"remove {name} from "
                        f"{EXTENSIONS}, or use it", level="warning")
                for name in sorted(set(listed) - set(used))]
    return problems, warnings


# --- placement and licences ---------------------------------------------------------------------


def placement(config):
    """Where the design system lives: `separate` (its own repository) or `embedded` (in design/ of
    the one product that uses it)."""
    return config.get("placement", "separate")


def repository_root(ds_dir, config):
    """The repository a design system lives in: its own folder (separate) or the product that
    embeds it in design/ (embedded)."""
    return ds_dir.parent if placement(config) == "embedded" else ds_dir


def boundary(ds_dir, config):
    """The folder whose files the pipeline may read and write: the Git working tree, so that a design
    system in a repository of several projects may share files with them, else repository_root."""
    root = repository_root(ds_dir, config)
    return work_tree(root) or root


def link_within(root, path):
    """The first symbolic link below the folder root on the way to an absolute path, or None, also
    when the path enters root through a link from outside."""
    current = Path(path.anchor)
    for step in path.parts[1:]:
        current = current / step
        if current.is_symlink():
            if current.is_relative_to(root):
                return current
            current = current.resolve()
    return None


def default_out(ds_dir, config):
    """Where `build` writes without --out: `out` of the configuration, relative to it, else dist/
    of a separate design system and dist/design-system/ of the product of an embedded one
    (spec/outputs.md)."""
    if "out" in config:
        return Path(os.path.normpath(ds_dir / config["out"]))
    if placement(config) == "embedded":
        return ds_dir.parent / "dist" / "design-system"
    return ds_dir / "dist"


def out_folder(ds_dir, config, given=None):
    """The folder of the release: `given` with --out, relative to the caller's folder, else the
    default, which lies in the repository. A symbolic link in the repository is never followed there."""
    out, root = Path(os.path.abspath(given)) if given else default_out(ds_dir, config), boundary(ds_dir, config)
    if not given and not out.is_relative_to(root):
        raise Failure([Finding(CONFIG, f"out {config['out']} lies outside the repository", "name a folder of the "
                               "repository in out, or pass --out for one elsewhere")])
    link = out if out.is_symlink() else link_within(root, out)
    if link:
        raise Failure([Finding(link, "is a symbolic link; a release is written and compared only in a folder "
                               "itself", "delete the link and run the build again, or pass --out")])
    return out.resolve()


def embedded_problems(ds_dir, config):
    if placement(config) == "embedded" and ds_dir.name != EMBEDDED_DIR:
        return [Finding(CONFIG, f"an embedded design system lives in {EMBEDDED_DIR}/ of its "
                        f"product, not in {ds_dir.name}/", f"move the design system into "
                        f"{EMBEDDED_DIR}/ of its product, or set placement to separate in {CONFIG}")]
    return []


def licence_text(ds_dir, config):
    """LICENSES/<licence>.txt of the design system's repository."""
    return repository_root(ds_dir, config) / "LICENSES" / f"{config['licence']}.txt"


def licence_problems(ds_dir, config):
    text, licence = licence_text(ds_dir, config), config["licence"]
    problem = foreign_file(boundary(ds_dir, config), text)
    if problem:  # the release would hold what the link points to
        return [Finding(CONFIG, f"licence {licence}: {shown(text)} {problem}",
                        f"put the text itself into LICENSES/{licence}.txt, and LICENSES/ itself into the repository")]
    if not text.is_file():
        how = ("write the organisation's terms into it" if licence.startswith("LicenseRef-")
               else f"copy the official text, for example with `reuse download {licence}`")
        return [Finding(CONFIG, f"licence {licence}: no licence text {shown(text)}",
                        f"add LICENSES/{licence}.txt to {repository_root(ds_dir, config)} and "
                        f"{how}")]
    if any(oc_tools.holds_placeholder(text, mark) for mark in (PLACEHOLDER, HANDBOOK_PLACEHOLDER)):
        notify(Finding(posix_relpath(text, ds_dir), "still holds the placeholder that init wrote",
                       f"replace it with the text of {licence}", level="warning"))
    return []


def reuse_toml(config, fonts):
    """REUSE.toml of a release: the design system's licence and copyright for its own files, each
    font's own for the copied font file and its licence text, and the brand's for brand/RIGHTS.md;
    the last matching entry wins."""
    def annotation(paths, copyright, licence):  # every holder; escaped to ASCII, as ds.py always wrote it
        lines = list(copyright)
        return oc_tools.reuse_annotation(paths, licence, lines[0] if len(lines) == 1 else lines, ascii=True)

    annotations = [annotation("**", holders(config["copyright"]), config["licence"])]
    groups = {}
    if fonts:
        groups[holders(fonts["brand"]["copyright"]), fonts["brand"]["licence"]] = {"brand/RIGHTS.md"}
    for font in (fonts or {}).get("fonts", []):
        groups.setdefault((holders(font["copyright"]), font["licence"]), set()).update(
            {font["file"], font_licence_text(font)})
    for (copyright, licence), paths in sorted(groups.items()):
        annotations.append(annotation(sorted(paths), copyright, licence))
    return oc_tools.reuse_toml(annotations, "Licences of this release (REUSE 3.3), written by tools/ds.py.")


HEX = re.compile(r"#[0-9a-fA-F]{6}")


def rgba(value, css=False):
    """sRGB components and alpha of a DTCG colour, from the value a release ships: the `hex` if
    given, else the sRGB components; other colour spaces need their hex fallback. The hex must match
    the components (spec/checks.md): within one step per channel, as in brand-base, or in another
    colour space within the just-noticeable difference of the colour clipped or gamut-mapped to
    sRGB. With css, a colour of another space as css/tokens.css shows it, which writes its components."""
    if not isinstance(value, dict):
        raise ValueError(f"not a DTCG colour object: {value!r}")
    given, space = value.get("hex"), value.get("colorSpace")
    if given is not None and not HEX.fullmatch(str(given)):
        raise ValueError(f"hex {given!r} is not #rrggbb")
    components = [0.0 if c == "none" else float(c) for c in value["components"]]
    if len(components) != 3:
        raise ValueError("a colour needs three components")
    rgb = ds_colour.to_srgb(space, components)
    if space != "srgb" and given is None:
        raise ValueError(f"colour space {space!r} without an sRGB hex fallback")
    mapped = ds_colour.clip(rgb) if space == "srgb" else ds_colour.gamut_mapped(rgb)
    if given is not None:
        fallback = [int(given[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        shown = [mapped] if space == "srgb" else [mapped, ds_colour.clip(rgb)]
        if not any(all(abs(round(a * 255) - round(b * 255)) <= 1 for a, b in zip(fallback, c))
                   or space != "srgb" and ds_colour.difference(fallback, c) <= ds_colour.JND for c in shown):
            raise ValueError(f"hex {given} does not match the components ({hex_colour(mapped)})")
        rgb = fallback
    alpha = value.get("alpha", 1)
    return mapped if css and space != "srgb" else rgb, 1.0 if alpha == "none" else float(alpha)


def colours_of(token):
    """The colour values inside a token: a colour, a border's colour, every shadow layer's colour
    and every gradient stop's colour."""
    kind, value = token["$type"], token["$value"]
    if kind == "color":
        return [value]
    if kind == "border":
        return [value["color"]]
    if kind == "shadow":
        return [layer["color"] for layer in (value if isinstance(value, list) else [value])]
    if kind == "gradient":
        return [stop["color"] for stop in value]
    return []


def colour_problems(resolved):
    """Every colour of every permutation must have an sRGB value (spec/checks.md)."""
    problems = []
    for permutation in resolved["permutations"]:
        where = label(permutation["input"])
        for token_id, token in permutation["tokens"].items():
            try:
                for value in colours_of(token):
                    rgba(value)
            except (KeyError, TypeError, ValueError) as error:
                problems.append(Finding(f"{token_id} [{where}]", str(error), f"give {token_id} an "
                                        "sRGB colour, or a colour of another space of DTCG "
                                        "2025.10 with its sRGB fallback as hex; a hex must match "
                                        "the components, so compute it again or remove it from an "
                                        "sRGB colour"))
    return problems


def over(fg, bg):
    """fg (components, alpha) composited over an opaque bg."""
    rgb, alpha = fg
    return [alpha * f + (1 - alpha) * b for f, b in zip(rgb, bg[0])], 1.0


luminance = oc_tools.relative_luminance  # WCAG 2.2, shared with brand.py so that both agree
ratio = oc_tools.contrast_ratio


def colour(tokens, token_id, css=False):
    token = tokens.get(token_id)
    if not token or token["$type"] != "color":
        raise ValueError(f"{token_id} is not a colour token")
    return rgba(token["$value"], css)


def pair_colours(tokens, pair, css=False):
    """The foreground and the opaque background of a contrast pair: a translucent background lies
    over the pair's `over` token."""
    under = pair.get("over", "surface.default")
    fg, bg = colour(tokens, pair["foreground"], css), colour(tokens, pair["background"], css)
    if bg[1] < 1:
        base = colour(tokens, under, css)
        if base[1] < 1:
            raise ValueError(f"{under} under a translucent background must be opaque")
        bg = over(bg, base)
    return fg, bg


def contrast(resolved, config):
    """The contrast report (json/contrast.json) and its misses, for every pair and permutation."""
    level, web = config["contrast"].get("level", "AA"), "css" in config.get("outputs", [])
    report, problems = {"level": level, "pairs": []}, []
    for pair in config["contrast"]["pairs"]:
        kind = pair.get("kind", "text")
        under = pair.get("over", "surface.default")
        # An own minimum (such as 7 for body text) only raises the level's (minimum_problems).
        minimum = max(THRESHOLDS[level][kind], pair.get("minimum", 0))
        own = minimum > THRESHOLDS[level][kind]
        entry = {**pair, "kind": kind, "minimum": minimum, "permutations": []}
        for permutation in resolved["permutations"]:
            tokens, where = permutation["tokens"], label(permutation["input"])
            name = f"{pair['foreground']} on {pair['background']} [{where}]"
            try:  # the flat values ship the hex, the CSS the components: the lower ratio counts
                shipped = [pair_colours(tokens, pair, css) for css in ((False, True) if web else (False,))]
            except (ValueError, KeyError) as error:
                if "must be opaque" in str(error):
                    hint = f"make {under} opaque, or set the pair's over in {CONFIG} to an opaque token"
                elif "is not a colour token" in str(error):
                    hint = (f"declare {error.args[0].split()[0]} as a colour token in every "
                            f"permutation, or change the pair in contrast.pairs of {CONFIG}")
                else:
                    hint = "give both colours an sRGB value, with a hex that matches its components"
                problems.append(Finding(name, str(error), hint))
                continue
            ratios = [ratio(over(fg, bg)[0], bg[0]) for fg, bg in shipped]
            value = min(ratios)
            measured = (f"; measured from the components, which {OUTPUTS['css']} ships, the hex values reach "
                        f"{math.floor(ratios[0] * 100) / 100} : 1") if value < ratios[0] else ""
            shown = math.floor(value * 100) / 100
            entry["permutations"].append(
                {"input": permutation["input"], "ratio": shown, "pass": value >= minimum}
            )
            if value < minimum:
                problems.append(Finding(
                    name, f"{shown} : 1 is below {minimum} : 1 ({kind}"
                    + (", own minimum)" if own else ")") + measured,
                    f"change {pair['foreground']} or {pair['background']} in [{where}] so the "
                    f"pair reaches {minimum} : 1 ({kind}, "
                    + (f"the pair's own minimum in {CONFIG}" if own else f"level {level}")
                    + f"); it has {shown} : 1"))
        report["pairs"].append(entry)
    return report, problems


def px(value):
    """A DTCG dimension in px (rem at 16 px)."""
    return value["value"] * (REM if value["unit"] == "rem" else 1)


def ms(value):
    return value["value"] * (1000 if value["unit"] == "s" else 1)


def units_of(value):
    """Every dimension or duration inside a token's value, as (property or None, {value, unit})."""
    if isinstance(value, dict) and set(value) == {"value", "unit"}:
        return [(None, value)]
    if isinstance(value, dict):
        return [(name, found) for name, part in value.items() for _, found in units_of(part)]
    return [found for part in value for found in units_of(part)] if isinstance(value, list) else []


def unit_problems(resolved):
    """DTCG 2025.10 knows px and rem for a dimension; Terrazzo also takes em, which has no value
    outside CSS, because it depends on the font size around it."""
    found = {}
    for permutation in resolved["permutations"]:
        for token_id, token in permutation["tokens"].items():
            for name, value in units_of(token["$value"]):
                if value["unit"] != "em":
                    continue
                size = token["$value"].get("fontSize") if token["$type"] == "typography" else None
                hint = "write it in px or rem"
                if name in ("letterSpacing", "lineHeight") and size and size["unit"] != "em":
                    hint += (f", for the font size of {token_id} "
                             f"{number(value['value'] * size['value'])}{size['unit']}")
                found.setdefault((token_id, name), Finding(
                    token_id, f"{name + ': ' if name else ''}{value['value']}em is no dimension of DTCG "
                    "2025.10, which has px and rem", hint))
    return list(found.values())


def font_name_problems(resolved):
    """Font names that css/tokens.css cannot hold: Terrazzo writes them in quotes, but as they are."""
    found = {}
    for permutation in resolved["permutations"]:
        for token_id, token in permutation["tokens"].items():
            if token["$type"] not in ("fontFamily", "typography"):
                continue
            value = token["$value"] if token["$type"] == "fontFamily" else token["$value"].get("fontFamily")
            for name in value if isinstance(value, list) else [value]:
                if isinstance(name, str) and re.search(r'["\\\x00-\x1f\x7f]', name):
                    found.setdefault((token_id, name), Finding(
                        token_id, f"the font name {name!r} holds a double quote, a backslash or a control "
                        f"character, which {OUTPUTS['css']} cannot hold", "write one font name per entry of the "
                        "list, without quotes around it"))
    return list(found.values())


def magnitude(token):
    kind, value = token["$type"], token["$value"]
    if kind == "dimension":
        return px(value)
    if kind == "duration":
        return ms(value)
    if kind == "typography":
        return px(value["fontSize"])
    return None


def scale_problems(resolved):
    problems = []
    for permutation in resolved["permutations"]:
        tokens, where = permutation["tokens"], label(permutation["input"])
        steps = sorted(
            (int(i.split(".")[1]), i) for i in tokens if re.fullmatch(r"space\.\d+", i)
        )
        ladders = [([i for _, i in steps], 1, True)]
        ladders += [([f"{g}.{n}" for n in names], d, False) for g, names, d in LADDERS]
        for ids, direction, strict in ladders:
            present = [(i, magnitude(tokens[i])) for i in ids if i in tokens]
            for (a, va), (b, vb) in itertools.pairwise(present):
                if va is None or vb is None:
                    continue
                step = (vb - va) * direction
                if step < 0 or (strict and step == 0):
                    word = "ascend" if direction > 0 else "descend"
                    problems.append(Finding(
                        f"{a} → {b} [{where}]", f"values should {word} ({va}, {vb})",
                        f"change {a} or {b} so the values {word}"
                        + (" strictly" if strict else "") + f" in [{where}]", level="warning"))
    return problems


def manifest_problems(manifest):
    """Problems of a manifest against the release manifest schema of common."""
    schema = read_json(next(p for p in MANIFEST_SCHEMAS if p.is_file()))
    return [
        f"{oc_release.MANIFEST}: {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
        for e in Draft202012Validator(schema).iter_errors(manifest)
    ]


LICENCE_ID = oc_tools.LICENCE_ID  # one identifier, no expression
LINE = re.compile(r"[^\n\r]*\S[^\n\r]*")  # a copyright line: one line, not blank


def copyright_ok(value):
    """A copyright: one line, or a list of lines for several holders (as in brand-base)."""
    lines = value if isinstance(value, list) else [value]
    return bool(lines) and all(isinstance(line, str) and LINE.fullmatch(line) for line in lines)


def holders(value):
    """The copyright lines of a copyright, as a tuple."""
    return tuple(value) if isinstance(value, list) else (value,)
FONT_FILE = re.compile(r"fonts/.+\.(woff2|woff|ttf|otf)")
FONT_STYLES = {"normal", "italic"}  # brand-base identity: `style`
FONT_WEIGHT = re.compile(r"([1-9]\d{0,3}) ([1-9]\d{0,3})")  # a range of a variable font


def font_licence_text(font):
    """The licence text of a font in the brand release: its licenceText (brand-base 0.2), else
    fonts/<licence>.txt."""
    return font.get("licenceText", f"fonts/{font['licence']}.txt")


def weight_ok(weight):
    """A CSS font weight 1 … 1000, or a range "100 900" of a variable font."""
    if isinstance(weight, int) and not isinstance(weight, bool):
        return 1 <= weight <= 1000
    match = FONT_WEIGHT.fullmatch(weight) if isinstance(weight, str) else None
    return bool(match) and all(1 <= int(w) <= 1000 for w in match.groups())


def font_problems(manifest):
    """Problems of the brand manifest's `fonts`, the fields this pipeline relies on beyond the
    manifest schema of brand-base. The manifest has passed that schema (brand_manifest_problems),
    which guarantees the form of the brand's licence and copyright and a list of fonts, each with
    a family, a style and a licence."""
    files, fonts = manifest["files"], manifest.get("fonts")
    shipped_files = sorted(f for f in files if FONT_FILE.fullmatch(f))
    if fonts is None:
        if shipped_files:
            return [f"ships {shipped_files[0]} but {oc_release.MANIFEST} has no fonts list"]
        return []
    problems = []
    if any(f.get("redistribute", True) is not False for f in fonts):
        # The copied fonts and RIGHTS.md keep the brand's licence and copyright (REUSE.toml).
        if "RIGHTS.md" not in files:
            problems.append("ships fonts but has no RIGHTS.md with the terms to pass on")
        if f"LICENSES/{manifest['licence']}.txt" not in files:
            problems.append(f"{oc_release.MANIFEST}: no licence text "
                            f"LICENSES/{manifest['licence']}.txt in the release")
    for i, font in enumerate(fonts):
        where = f"{oc_release.MANIFEST}: fonts[{i}]"
        if font["style"] not in FONT_STYLES:
            problems.append(f"{where}: style {font['style']!r} is not one of {sorted(FONT_STYLES)}")
        if not weight_ok(font.get("weight", 400)):
            problems.append(f"{where}: weight {font.get('weight')!r} is not 1 … 1000 or a range "
                            "such as \"100 900\"")
        if font.get("redistribute", True) is False:
            continue  # not shipped: the release has no file for it
        file = font.get("file")
        if file not in files:
            problems.append(f"{where}: {font['family']}: the file {file!r} is not in the release")
            continue
        if "sha256" in font and font["sha256"] != files[file]["sha256"]:
            problems.append(f"{where}: the sha256 of {file} differs from the files table")
        if font_licence_text(font) not in files:
            problems.append(f"{where}: no licence text {font_licence_text(font)} in the release")
        if "copyright" not in font:  # its form is the schema's
            problems.append(f"{where}: {font['family']}: a shipped font needs its copyright")
    return problems


VENDOR_AGAIN = "vendor the brand release again unchanged from its release (never edit its files)"
FIX_BRAND = "fix this in the brand's repository and vendor its new release"


def standard_problems(manifest):
    """Problems of the `standard` a brand release names: brand-base, of no newer major version."""
    standard = manifest.get("standard") if isinstance(manifest, dict) else None
    name = standard.get("name") if isinstance(standard, dict) else None
    version = standard.get("version") if isinstance(standard, dict) else None
    if name != BRAND_BASE:
        named = f"names the standard {name!r}" if name else "names no standard"
        return [Finding(oc_release.MANIFEST, f"{named}, not {BRAND_BASE}: no brand release",
                        f"vendor the dist/ of a brand built with brand-base, whose manifest names "
                        f"the standard {BRAND_BASE}")]
    # Without a version to compare, the manifest schema reports it.
    if isinstance(version, str) and oc_tools.is_version(version) and (
            oc_tools.version_tuple(version)[0] > BRAND_BASE_KNOWN[0]):
        return [Finding(oc_release.MANIFEST, f"built with brand-base {version}, a newer major version than "
                        "this design-system-base knows", "vendor a release of design-system-base that knows "
                        f"brand-base {version}")]
    return []


def brand_manifest_problems(manifest):
    """Problems of a brand release's manifest against the manifest schema of brand-base, with
    the release manifest schema of common it references by its $id; offline, from the schemas of
    this base. Fields this version does not know are ignored (spec/releases.md of common)."""
    common = read_json(next(p for p in MANIFEST_SCHEMAS if p.is_file()))
    schema = read_json(next(p for p in BRAND_MANIFEST_SCHEMAS if p.is_file()))
    registry = Registry().with_resource(common["$id"], Resource.from_contents(common))
    errors = Draft202012Validator(schema, registry=registry).iter_errors(manifest)
    errors = [e for e in errors if e.validator != "additionalProperties"
              and "propertyNames" not in e.absolute_schema_path]
    hint = (f"{FIX_BRAND}: its manifest.json must follow the manifest schema of brand-base "
            "(schemas/brand-base/v1/manifest.schema.json of design-system-base)")
    # Of an error with alternatives (anyOf, oneOf), the one that fits the value best.
    errors = [best_match([e]) for e in errors]
    return [
        Finding(oc_release.MANIFEST, f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: "
                f"{e.message}", hint)
        for e in sorted(errors, key=lambda e: [str(p) for p in e.absolute_path])
    ]


def brand_release_problems(root):
    """Problems of a vendored brand release and its manifest, None if it has none to read: it
    matches its manifest, names brand-base as its standard and follows the manifest schema of
    brand-base. One built with a newer minor version than this base knows is a warning."""
    problems = oc_release.verify(root)
    if problems:
        return problems, None
    manifest = read_json(root / oc_release.MANIFEST)
    problems = standard_problems(manifest) or brand_manifest_problems(manifest)
    if not problems and oc_tools.version_tuple(manifest["standard"]["version"])[:2] > BRAND_BASE_KNOWN:
        version = manifest["standard"]["version"]
        notify(Finding(root / oc_release.MANIFEST, f"built with brand-base {version}, newer than the "
                       f"{'.'.join(map(str, BRAND_BASE_KNOWN))} this design-system-base knows", "vendor a "
                       f"release of design-system-base that knows brand-base {version}", level="warning"))
    return problems, manifest


def brand_hint(problems, manifest):
    """A release that differs from its manifest is vendored again; a manifest that lacks a field
    is fixed where the brand is built."""
    return hinted(problems, FIX_BRAND if manifest is not None else VENDOR_AGAIN)


def find_brand(ds_dir, config):
    """The vendored brand release: its folder and manifest, verified (spec/checks.md)."""
    if "brand" not in config:
        return None
    root = (ds_dir / config["brand"]).resolve()
    problems, manifest = brand_release_problems(root)
    if not problems:
        problems = font_problems(manifest)
    if problems:
        missing = manifest is None and not (root / oc_release.MANIFEST).is_file()
        hint = (f"vendor the brand release (the dist/ of a brand-base tag) into {config['brand']}, "
                f"or point brand in {CONFIG} to it") if missing else None
        found = hinted(problems, hint) if hint else brand_hint(problems, manifest)
        raise Failure(located(config["brand"], found))
    return {"dir": root, "manifest": manifest}


def brand_fonts(brand):
    """The shipped web fonts of the brand release's manifest (none of those it marks web: false, for
    office programs): family, weight, style, file, sha256, licence and copyright, with the brand's
    licence and copyright (json/fonts.json); None if there is none."""
    if brand is None:
        return None
    manifest = brand["manifest"]
    faces = [
        {
            "family": font["family"],
            "weight": font.get("weight", 400),
            "style": font["style"],
            "file": font["file"],
            "sha256": manifest["files"][font["file"]]["sha256"],
            "licence": font["licence"],
            "copyright": font["copyright"],
            **{key: font[key] for key in ("licenceText", "unicodeRange") if key in font},
        }
        for font in manifest.get("fonts", [])
        if font.get("redistribute", True) is not False and font.get("web", True)
    ]
    if not faces:
        return None
    brand_info = {k: manifest[k] for k in ("name", "version", "licence", "copyright")}
    return {"brand": brand_info, "fonts": faces}


def resolver_files(resolver):
    """The resolver's source files per set and modifier: {"sets": {name: [paths]}, "modifiers":
    {name: [paths]}}, read from the resolver file itself."""
    try:
        data = read_json(resolver)
    except (OSError, ValueError) as error:
        raise Failure([Finding(resolver.name, str(error), f"fix the JSON syntax of {resolver.name}")])
    if not isinstance(data, dict):
        raise Failure([Finding(resolver.name, "not a resolver object", "write a DTCG resolver "
                               "object with sets, modifiers and resolutionOrder (spec/modes.md)")])
    shape = resolver_shape_problems(data) or source_ref_problems(data, resolver)
    if shape:
        raise Failure(located(resolver.name, shape))
    refs = lambda sources: [
        (resolver.parent / s["$ref"].split("#")[0]).resolve()
        for s in sources
        if isinstance(s, dict) and isinstance(s.get("$ref"), str) and not s["$ref"].startswith("#")
    ]
    inline = lambda sources: sum(
        1 for s in sources
        if not (isinstance(s, dict) and isinstance(s.get("$ref"), str) and not s["$ref"].startswith("#"))
    )
    modifiers = data.get("modifiers", {})
    every = [s for v in data.get("sets", {}).values() for s in v.get("sources", [])]
    every += [s for m in modifiers.values() for c in m["contexts"].values() for s in c]
    return {
        "refs": [s["$ref"] for s in every if isinstance(s, dict) and "$ref" in s],
        "sets": {n: refs(v.get("sources", [])) for n, v in data.get("sets", {}).items()},
        "modifiers": {
            n: [f for c in v.get("contexts", {}).values() for f in refs(c)]
            for n, v in modifiers.items()
        },
        "inline": {
            "brand set": inline(data.get("sets", {}).get("brand", {}).get("sources", [])),
            "brand modifier": sum(inline(c) for c in modifiers.get("brand", {}).get("contexts", {}).values()),
        },
        "brand default": refs(modifiers.get("brand", {}).get("contexts", {}).get(
            modifiers.get("brand", {}).get("default"), [])),
        "brand overrides": brand_override_problems(data, resolver),
    }


def resolver_shape_problems(data):
    """The resolver's structure as the pipeline reads it; Terrazzo validates the rest."""
    problems = []
    sets, modifiers = data.get("sets", {}), data.get("modifiers", {})
    if not isinstance(sets, dict) or not all(
            isinstance(s, dict) and isinstance(s.get("sources", []), list) for s in sets.values()):
        problems.append(Finding("resolver", "sets must be an object of sets with a list of "
                                "sources", 'write each set as {"sources": [{"$ref": '
                                '"<file>.json"}]}'))
    if not isinstance(modifiers, dict) or not all(
            isinstance(m, dict) and isinstance(m.get("contexts"), dict)
            and all(isinstance(c, list) for c in m["contexts"].values())
            and isinstance(m.get("default"), str) for m in modifiers.values()):
        problems.append(Finding("resolver", "modifiers must be an object of modifiers with "
                                "contexts (lists of sources) and a default context",
                                'write each modifier as {"contexts": {"<context>": [<sources>]}, '
                                '"default": "<context>"}'))
    order = data.get("resolutionOrder")
    if not isinstance(order, list) or not all(
            isinstance(e, dict) and set(e) == {"$ref"} and isinstance(e["$ref"], str)
            and re.fullmatch(r"#/(sets|modifiers)/[^/]+", e["$ref"]) for e in order):
        text = ("resolutionOrder must only refer to named sets and modifiers "
                '({"$ref": "#/sets/<name>"} or {"$ref": "#/modifiers/<name>"})')
        problems.append(Finding("resolver", text, 'list only {"$ref": "#/sets/<name>"} and '
                                '{"$ref": "#/modifiers/<name>"} in resolutionOrder'))
    return problems


def source_ref_problems(data, resolver):
    """A source is inline tokens or a plain relative path to a JSON file: no scheme, fragment,
    query, percent escape, backslash or control character, and no symbolic link on the way, so
    the pipeline reads exactly the file Terrazzo reads, offline."""
    sources = [s for v in data.get("sets", {}).values() for s in v.get("sources", [])]
    sources += [s for v in data.get("modifiers", {}).values() for c in v["contexts"].values() for s in c]
    problems = []
    for source in sources:
        if not (isinstance(source, dict) and "$ref" in source):
            continue
        ref = source["$ref"]
        if (not isinstance(ref, str) or not ref.endswith(".json") or ref.startswith("/")
                or re.search(r"^[A-Za-z][A-Za-z0-9+.-]*:|[#?%\\]|[\x00-\x1f\x7f]", ref)):
            problems.append(Finding("resolver", f"source {ref!r} is no plain relative path to a "
                                    "JSON file", "write the source as a relative path to a .json "
                                    "file, without scheme, fragment, query or escapes"))
            continue
        if passes_link(os.path.join(resolver.parent, ref)):
            problems.append(Finding("resolver", f"source {ref!r} passes a symbolic link",
                                    "point the source to the file itself, not through a symbolic "
                                    "link"))
    return problems


def reference_problems(files, resolver, repository, brand):
    """Every source lies in the repository or in the brand release, and every `$ref` in it stays in its
    file: Terrazzo would fetch a URL and open any other file, also outside the repository. Reads the
    keys as they stand, so a second `$ref` of one object counts too."""
    sources = {p for key in ("sets", "modifiers") for paths in files[key].values() for p in paths}
    problems = [Finding("resolver", f"source {shown(path)} lies outside the repository", "copy the file into the "
                        "repository, or vendor it there as a release")
                for path in sorted(sources)
                if not any(path.is_relative_to(root) for root in (repository, *([brand["dir"]] if brand else [])))]
    if problems:
        return problems
    for path in sorted(sources | {resolver}):
        references = []

        def collect(pairs):
            references.extend(v for k, v in pairs if k == "$ref" and isinstance(v, str) and not v.startswith("#"))
            return dict(pairs)
        try:
            json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=collect)
        except (OSError, ValueError) as error:
            problems.append(Finding(path, f"is no plain JSON file: {error}", f"create {shown(path)} or fix its JSON "
                                    "syntax"))
        allowed = files["refs"] if path == resolver else []
        problems += [Finding(path, f"$ref {ref!r} leads out of the file", "refer to a token with {its.name} or with "
                             "a pointer #/… in the file; only the sources of the resolver name other files")
                     for ref in references if ref not in allowed]
    return problems


def brand_override_problems(data, resolver):
    """Brand names (color.palette, color.context, color.role) come only from brand releases: no
    other set or modifier may declare them, so nothing overrides a verified brand."""
    sources = [(f"set '{n}'", s) for n, v in data.get("sets", {}).items() if n != "brand"
               for s in v.get("sources", [])]
    sources += [(f"modifier '{n}'", s) for n, v in data.get("modifiers", {}).items() if n != "brand"
                for c in v["contexts"].values() for s in c]
    problems = []
    for where, source in sources:
        tokens = source
        if isinstance(source, dict) and isinstance(source.get("$ref"), str) and not source["$ref"].startswith("#"):
            try:
                tokens = read_json(resolver.parent / source["$ref"])
            except (OSError, ValueError) as error:
                problems.append(Finding("resolver", f"{where} reads {source['$ref']}, which is no "
                                        f"plain JSON file: {error}", f"create {source['$ref']} or "
                                        "fix its JSON syntax"))
                continue
        colour = tokens.get("color") if isinstance(tokens, dict) else None
        for name in sorted(set(colour or {}) & {"palette", "context", "role"}):
            problems.append(Finding("resolver", f"{where} declares color.{name}, which only a "
                                    "brand release may declare", f"rename color.{name} in {where} "
                                    "to an own primitive group such as color.gray; brand colours "
                                    "come only from the brand release"))
    return problems


def brand_set_problems(files, config, brand):
    """The resolver's set `brand` must read the brand release named in design-system.json; with a
    modifier `brand`, there is no such set and the modifier's default context reads it instead."""
    tokens = f"{config.get('brand', 'external/brand/').rstrip('/')}/tokens/tokens.json"
    problems = [Finding("resolver", f"the {where} has a source that is no file of a brand release",
                        f"replace the inline tokens of the {where} with a $ref to the brand "
                        "release's tokens/tokens.json")
                for where, count in files["inline"].items() if count] + files["brand overrides"]
    if "brand" in files["modifiers"]:
        if "brand" in files["sets"]:
            problems.append(Finding("resolver", "with a modifier 'brand', every brand is a context "
                                    "of it; a set 'brand' would fill missing names from the "
                                    "default brand", "remove the set brand and make every brand a "
                                    "context of the modifier brand"))
        elif brand and not (files["brand default"]
                            and all(p.is_relative_to(brand["dir"]) for p in files["brand default"])):
            problems.append(Finding("resolver", "the default context of modifier 'brand' must read "
                                    f"the brand release {config['brand']}", "let the default "
                                    f"context of modifier brand read {tokens}"))
        return problems
    sources = files["sets"].get("brand")
    if sources is None:
        return problems
    if brand is None:
        return [Finding("resolver", f"set 'brand' but {CONFIG} names no brand release",
                        f"set brand in {CONFIG} to the vendored brand release, such as "
                        "external/brand/")]
    return problems + [
        Finding("resolver", f"set 'brand' reads {shown(path)}, which is outside the brand release "
                f"{config['brand']}", f"let the set brand read {tokens} only")
        for path in sources
        if not path.is_relative_to(brand["dir"])
    ]


def brand_modifier_problems(files, repository, brand):
    """Every source a context of the modifier `brand` reads must lie in a brand release inside
    the design system's repository (vendored, or built into dist/brand/ of the product of an
    embedded one) that matches its manifest and lists the file; find_brand has checked `brand`."""
    problems, checked = [], {brand["dir"]: []} if brand else {}
    for path in files["modifiers"].get("brand", []):
        root = next((d for d in path.parents if d.is_relative_to(repository) and d != repository
                     and (d / oc_release.MANIFEST).is_file()), None)
        if root is None:
            problems.append(Finding("resolver", f"modifier 'brand' reads {shown(path)}, which lies in no "
                                    "vendored brand release", "vendor that brand's release into "
                                    "the repository, such as external/<brand>/, and read its "
                                    "tokens/tokens.json"))
            continue
        if root not in checked:
            checked[root], manifest = brand_release_problems(root)
            # The folder of the release with a trailing /, as `brand` in design-system.json names it.
            problems += located(f"{shown(root)}/", brand_hint(checked[root], manifest))
        if not checked[root] and not path.is_file():
            problems.append(Finding("resolver", f"modifier 'brand' reads {shown(path)}, which is missing",
                                    "point the context to the tokens/tokens.json of that release"))
    return problems


def fill_problems(resolved, config):
    """Every `content.on-<x>` needs the fill `<x>.default` and a contrast pair on it."""
    ids = {i for p in resolved["permutations"] for i in p["tokens"]}
    pairs = {(p["foreground"], p["background"]) for p in config["contrast"]["pairs"]}
    problems = []
    for token_id in sorted(ids):
        if not re.fullmatch(r"content\.on-[^.]+", token_id):
            continue
        fill = token_id.removeprefix("content.on-") + ".default"
        if fill not in ids:
            problems.append(Finding(token_id, f"no fill {fill} for it", f"add the token {fill}, or "
                                    f"remove {token_id}"))
        elif (token_id, fill) not in pairs:
            problems.append(Finding(token_id, f"no contrast pair with {fill} in {CONFIG}",
                                    f'add {{"foreground": "{token_id}", "background": "{fill}"}} '
                                    f"to contrast.pairs in {CONFIG}"))
    return problems


def pair_problems(resolved, config):
    """Contrast pairs of vocabulary names that are missing (spec/checks.md): those of WEB_PAIRS are
    errors when the release has the css output, because every web page stands on them; the others are
    warnings."""
    ids = {i for p in resolved["permutations"] for i in p["tokens"]}
    intents = read_json(BASE / "vocabulary" / "v1.json")["intents"]
    web, kinds = "css" in config.get("outputs", []), {}
    for pair in config["contrast"]["pairs"]:
        kinds.setdefault((pair["foreground"], pair["background"]), set()).add(pair.get("kind", "text"))
    paired, problems = {foreground for foreground, _ in kinds}, []
    coloured = {i for i in ids if all(p["tokens"][i]["$type"] == "color" for p in resolved["permutations"]
                                      if i in p["tokens"])}

    def missing(foreground, background, message, kind="text", level="warning"):
        other = [i for i in (foreground, background) if i in ids and i not in coloured]
        if other:  # a pair takes only colour tokens, so nobody could add this one
            problems.append(Finding(foreground, f"{other[0]} is no token of the $type color, so nothing checks the "
                                    f"contrast of {foreground} on {background}", f"give {other[0]} the $type color, "
                                    "or check the contrast by hand", level="warning"))
            return
        pair = {"foreground": foreground, "background": background, **({"kind": kind} if kind != "text" else {})}
        problems.append(Finding(foreground, message, (f"add {json.dumps(pair)}" if background in ids else
                                f"add a pair of {foreground} and the background it stands on")
                                + f" to contrast.pairs in {CONFIG}", level=level))

    for foreground, background, kind in WEB_PAIRS:
        found = kinds.get((foreground, background), set())
        if {foreground, background} <= ids and not (found if kind == "non-text" else kind in found):
            missing(foreground, background, f"no contrast pair of the kind {kind} with {background} in {CONFIG}"
                    + (", which every web page needs" if web else ""), kind, "error" if web else "warning")
    for token_id in sorted(ids - {foreground for foreground, _, _ in WEB_PAIRS}):
        category, _, role = token_id.partition(".")
        if re.fullmatch(r"content\.on-[^.]+", token_id):
            fill = role.removeprefix("on-")
            if kinds.get((token_id, f"{fill}.default")) == {"non-text"}:
                missing(token_id, f"{fill}.default", f"has only a non-text pair with {fill}.default, so its text may "
                        "be unreadable")
            for state in ("hover", "pressed"):
                if f"{fill}.{state}" in ids and (token_id, f"{fill}.{state}") not in kinds:
                    missing(token_id, f"{fill}.{state}", f"no contrast pair with {fill}.{state}")
        elif token_id not in paired and (
                token_id == "border.input" or role == "text" and category in intents
                or category == "content" and role in ("muted", "subtle", "inverse")):  # WCAG 1.4.3 exempts disabled
            surface = "surface.inverse" if role == "inverse" else "surface.default"
            missing(token_id, surface, "in no contrast pair, so nothing checks that it can be read or seen",
                    "non-text" if category == "border" else "text")
    return problems


# The $type of the tokens of a vocabulary name: the first pattern that matches counts.
COLOURS = "surface|neutral|brand|action|info|success|warning|danger|link|data|decorative"
TYPES = [(re.compile(pattern), kinds) for pattern, kinds in (
    (r"border\.width.*|(space|radius|size|focus|breakpoint)\..+|font\.size\..+", ("dimension",)),
    (r"shadow\.color|content\..+", ("color",)),
    (rf"({COLOURS})\..+", ("color", "gradient")),
    (r"border\..+", ("color", "border")),
    (r"shadow\..+", ("shadow",)),
    (r"font\.weight\..+", ("fontWeight", "number")),
    (r"font\.line-height\..+|layout\..+", ("number", "dimension")),
    (r"font\..+", ("fontFamily",)),
    (r"text\..+", ("typography",)),
    (r"duration\..+", ("duration",)),
    (r"easing\..+", ("cubicBezier",)),
    (r"(layer|opacity)\..+", ("number",)),
)]


def type_problems(resolved, own):
    """Warnings for a token whose $type does not fit its name, such as a radius that is a colour;
    names with an own part are free."""
    found = {}
    for permutation in resolved["permutations"]:
        for token_id, token in permutation["tokens"].items():
            fitting = next((kinds for pattern, kinds in TYPES if pattern.fullmatch(token_id)), None)
            if (fitting and token["$type"] not in fitting and token_id not in found
                    and not any(part.removeprefix("on-").startswith(own) for part in token_id.split("."))):
                found[token_id] = Finding(
                    token_id, f"has the $type {token['$type']}, not {' or '.join(fitting)}, as its name says",
                    f"give {token_id} a value of the $type {fitting[0]}, or rename it for what it is", level="warning")
    return list(found.values())


def required_problems(resolved, config=None):
    """The core contents of spec/contents.md: every core token and group, at least one modifier (a
    mode context) and a $description on every semantic token. They are warnings, except the tokens
    of WEB_ESSENTIAL when the release has the css output: a web product's focus ring and base
    colours vanish without them."""
    ids = {i for p in resolved["permutations"] for i in p["tokens"]}
    web = "css" in (config or {}).get("outputs", [])
    problems = []
    for name, what, example in REQUIRED:
        group = name.removesuffix(".*") if name.endswith(".*") else None
        if group is None and name not in ids and web and name in WEB_ESSENTIAL:
            problems.append(Finding(name, f"missing: a design system with the css output needs "
                                    f"{what}, or products lose it (spec/contents.md)", f"add the "
                                    f"token {name} to the set semantic"))
        elif group is None and name not in ids:
            problems.append(Finding(name, f"missing: a design system should have {what} "
                                    "(spec/contents.md)", f"add the token {name} to the set "
                                    "semantic", level="warning"))
        elif group is not None and not any(i.split(".")[0] == group for i in ids):
            problems.append(Finding(name, f"missing: a design system should have {what}, at least "
                                    f"one token under {group} (spec/contents.md)", f"add a token "
                                    f"such as {example} to the set semantic", level="warning"))
    if not resolved["modifiers"]:
        problems.append(Finding("resolver", "no modifier: a design system should have at least "
                                "one mode context (spec/contents.md)", "add the modifier "
                                "colorScheme with the context light (and dark) to the resolver "
                                "and its resolutionOrder", level="warning"))
    described = {i for p in resolved["permutations"] for i, t in p["tokens"].items()
                 if t.get("$description")}
    problems += [Finding(token_id, "has no $description (spec/contents.md)", f"add a "
                         f"$description to {token_id} in the set semantic: what it is for",
                         level="warning")
                 for token_id in sorted(ids - described)]
    return problems


def minimum_problems(config):
    """An own minimum of a contrast pair is never below the level's minimum for its kind."""
    level = config["contrast"].get("level", "AA")
    problems = []
    for index, pair in enumerate(config["contrast"]["pairs"]):
        kind = pair.get("kind", "text")
        if pair.get("minimum", THRESHOLDS[level][kind]) < THRESHOLDS[level][kind]:
            problems.append(Finding(
                f"{CONFIG}#/contrast/pairs/{index}/minimum",
                f"{pair['minimum']} : 1 is below the {level} minimum {THRESHOLDS[level][kind]} : 1 "
                f"({kind})", f"raise the minimum of {pair['foreground']} on {pair['background']} "
                f"to at least {THRESHOLDS[level][kind]}, or remove it to use the level's"))
    return problems


def analyse(ds_dir, workdir, release=False):
    """Loads, resolves and checks a design system; raises Failure with every problem found. With
    release, as in a build, a changelog without a section for VERSION is an error, not a warning."""
    check_base()
    config = load_config(ds_dir)
    problems = embedded_problems(ds_dir, config)
    problems += minimum_problems(config) + licence_problems(ds_dir, config)
    if problems:
        raise Failure(problems)
    version = design_version(ds_dir)
    try:
        changelog_entry(ds_dir, version)
    except Failure as missing:
        if release:
            raise
        for problem in missing.problems:
            notify(Finding(problem.where, f"{problem.message}; build fails without it", problem.hint, level="warning"))
    brand = find_brand(ds_dir, config)
    fonts = brand_fonts(brand)
    resolver = resolver_path(ds_dir, config)
    if not resolver.is_file():
        raise Failure([Finding(CONFIG, f"resolver {config['resolver']} not found", "create the "
                               f"resolver file, or point resolver in {CONFIG} to it")])
    files = resolver_files(resolver)
    repository = boundary(ds_dir, config)
    problems = brand_set_problems(files, config, brand)
    problems += brand_modifier_problems(files, repository, brand)
    problems = problems or reference_problems(files, resolver, repository, brand)
    if problems:
        raise Failure(problems)
    resolved = resolve(ds_dir, config, node_modules(ds_dir), workdir)
    vocabulary = read_json(BASE / "vocabulary" / "v1.json")
    problems = modifier_problems(resolved["modifiers"], resolved["sets"], vocabulary)
    problems += system_setting_problems(config, resolved["modifiers"], vocabulary)
    ids = sorted({i for p in resolved["permutations"] for i in p["tokens"]})
    own, warnings = extension_problems(ds_dir, ids, resolved["modifiers"], vocabulary)
    for warning in own + warnings + deprecated_names(ids, vocabulary):
        notify(warning)
    for token_id in ids:
        problems += name_problems(token_id, vocabulary)
        missing = [label(p["input"]) for p in resolved["permutations"] if token_id not in p["tokens"]]
        if missing:
            problems.append(Finding(token_id, f"missing in {'; '.join(missing)}", f"declare "
                                    f"{token_id} in the set semantic, so every permutation has "
                                    "it, and override it only in modifier contexts"))
    for kind, convert in (("CSS", lambda i: i.replace(".", "-")), ("flat", camel)):
        seen = {}
        for token_id in ids:
            seen.setdefault(convert(token_id), []).append(token_id)
        problems += [Finding(" and ".join(same), f"both become the {kind} name {name}",
                             f"rename one of {', '.join(same)}")
                     for name, same in seen.items() if len(same) > 1]
    problems += colour_problems(resolved) + unit_problems(resolved)
    problems += font_name_problems(resolved) if "css" in config["outputs"] else []
    report, misses = contrast(resolved, config)
    problems += misses + fill_problems(resolved, config)
    for finding in (scale_problems(resolved) + required_problems(resolved, config) + pair_problems(resolved, config)
                    + type_problems(resolved, vocabulary["ownPrefix"])):
        if finding.level == "error":
            problems.append(finding)
        else:
            notify(finding)
    if problems:
        raise Failure(problems)
    return config, version, resolved, report, fonts, brand


# --- outputs ------------------------------------------------------------------------------------


def attribute(modifier):
    if modifier == "colorScheme":
        return "data-theme"
    return "data-" + re.sub(r"(?<=[a-z0-9])([A-Z])", r"-\1", modifier).lower()


def selector(input, system, names):
    """Selector of an element whose modifiers not in `system` come from attributes on it or its
    nearest ancestor that sets them, and whose modifiers in `system` come from no attribute."""
    unset = "".join(f":not([{attribute(n)}]):not([{attribute(n)}] *)" for n in system)
    chosen = [n for n in names if n not in system]
    if not chosen:
        return ":root" + "".join(f":not([{attribute(n)}])" for n in names)
    if len(chosen) == 1:
        return f'[{attribute(chosen[0])}="{input[chosen[0]]}"]' + unset
    parts = [":is(" + ", ".join(f"[{attribute(n)}]" for n in chosen) + ")"]
    for n in chosen:
        a = attribute(n)
        v = f'[{a}="{input[n]}"]'
        parts.append(f":is({v}, :not([{a}]):is({v} *):not({v} [{a}]:not({v}) *))")
    return "".join(parts) + unset


def css_groups(resolved):
    """The varying tokens by the modifiers that change them, {(modifier, ...): [token, ...]}: a
    duration that only `motion` changes needs no rule for the other modifiers. When no token depends
    on `colorScheme`, it joins the first group, because the rules of a group with it set the CSS
    `color-scheme`, and Terrazzo writes no rule without tokens."""
    names, groups = list(resolved["modifiers"]), {}
    values = {tuple(p["input"][n] for n in names): p["tokens"] for p in resolved["permutations"]}
    for token_id in sorted(next(iter(values.values()))):
        changing = tuple(
            name for at, name in enumerate(names)
            if any(values[key].get(token_id) != values[key[:at] + (context,) + key[at + 1:]].get(token_id)
                   for key in values for context in resolved["modifiers"][name]["contexts"]))
        if changing:
            groups.setdefault(changing, []).append(token_id)
    if groups and "colorScheme" in names and not any("colorScheme" in group for group in groups):
        first = next(iter(groups))
        joined = tuple(name for name in names if name == "colorScheme" or name in first)
        groups = {joined if group == first else group: ids for group, ids in groups.items()}
    return groups


def css_entries(resolved, media=MEDIA):
    """The rules of tokens.css in cascade order: the default permutation on :root, then for every
    group of tokens that the same modifiers change (css_groups) each permutation of these modifiers
    per source of its contexts (attribute or system setting, `media` per modifier and context),
    fewest media first."""
    default = {n: m["default"] for n, m in resolved["modifiers"].items()}
    varying = css_groups(resolved)
    scheme = lambda input: input.get("colorScheme") if input.get("colorScheme") in SCHEMES else None
    entries = [{
        "input": default, "include": None, "label": f"default: {label(default)}",
        "media": [], "selectors": [":root"], "comments": True,
        "scheme": scheme(default),
    }]
    rules = {}
    for at, names in enumerate(varying):
        for contexts in itertools.product(*(resolved["modifiers"][n]["contexts"] for n in names)):
            input = dict(zip(names, contexts))
            for size in range(len(names) + 1):
                for system in itertools.combinations(names, size):
                    if any(input[n] != default[n] and (n, input[n]) not in media for n in system):
                        continue
                    queries = tuple(media[n, input[n]] for n in system if input[n] != default[n])
                    if len(queries) > 1:  # joined by and, which `or` may stand next to only in parentheses
                        queries = tuple(f"({q})" if " or " in q else q for q in queries)
                    if size == len(names) and not queries:
                        continue  # the :root rule
                    rules.setdefault((at, names, contexts, queries), []).append(
                        selector(input, system, names))
    for (_, names, contexts, queries), selectors in sorted(
            rules.items(), key=lambda rule: (len(rule[0][3]), rule[0][0])):
        input = dict(zip(names, contexts))
        entries.append({
            "input": {**default, **input}, "include": varying[names], "label": label(input),
            "media": list(queries), "selectors": selectors, "comments": False,
            "scheme": scheme(input),
        })
    return entries, varying


def build_css(ds_dir, config, resolved, modules, workdir):
    entries, _ = css_entries(resolved, system_settings(config))
    # Breakpoints are data, not CSS variables: media queries cannot read variables.
    ids = sorted({i for p in resolved["permutations"] for i in p["tokens"]
                  if not i.startswith("breakpoint.")})
    for e in entries:
        if e["include"] is not None:
            e["include"] = [i for i in e["include"] if i in ids]
        e["label"] = e["label"].replace("*/", "* /")  # it becomes a comment
    entries = [e for e in entries if e["include"] is None or e["include"]]
    prefix = config.get("cssPrefix", "ds")
    deprecated = {i: f"Deprecated: {note}" if note else "Deprecated."
                  for i, note in deprecations(resolved).items()}
    default = next(p for p in resolved["permutations"] if p["input"] == entries[0]["input"])
    described = {i: " ".join(str(token.get("$description", "")).split()).replace("*/", "* /")
                 for i, token in default["tokens"].items()}
    comments = {f"--{prefix}-{i.replace('.', '-')}": [
        note for note in (described.get(i), deprecated.get(i)) if note] for i in ids}
    data = {"prefix": prefix, "ids": ids, "entries": entries, "comments": comments}
    imports = [
        ("css", entry(modules, "@terrazzo/plugin-css")),
        ("{ transformCSSValue }", entry(modules, "@terrazzo/token-tools", "./css")),
        ("{ cssOptions, withoutComments }", (TOOLS / "terrazzo.mjs").as_uri()),
    ]
    plugin = f"withoutComments(css(cssOptions({json.dumps(data)}, transformCSSValue)))"
    out = terrazzo(modules, workdir / "css", resolver_path(ds_dir, config), imports, plugin)
    css = (out / "tokens.css").read_text(encoding="utf-8")
    written = set(re.findall(r"^\s*(--[\w-]+):", css, flags=re.M))
    lost = [i for i in ids if not any(name == variable or name.startswith(f"{variable}-") for name in written
                                      for variable in [f"--{prefix}-{i.replace('.', '-')}"])]
    if lost:
        raise Failure([Finding(i, f"has no variable in {OUTPUTS['css']}", f"give {i} a value of a DTCG 2025.10 type "
                               "that CSS can hold") for i in lost])
    return css


def number(value):
    value = round(value, 4)
    return int(value) if value == int(value) else value


def hex_colour(rgb, alpha=1.0):
    """#rrggbb, or #rrggbbaa for a translucent colour."""
    channels = [*rgb, alpha] if round(alpha * 255) < 255 else rgb
    return "#" + "".join(f"{round(min(max(c, 0), 1) * 255):02x}" for c in channels)


def camel(token_id):
    words = [w for w in re.split(r"[.\-]", token_id) if w]
    return words[0] + "".join(w[:1].upper() + w[1:] for w in words[1:])


def flat(token, fonts):
    """A token as a flat value for platforms without modes (spec/outputs.md)."""
    kind, value = token["$type"], token["$value"]
    if kind == "color":
        return hex_colour(*rgba(value))
    if kind == "dimension":
        return number(px(value))
    if kind == "duration":
        return number(ms(value))
    if kind == "fontFamily":
        return value[0] if isinstance(value, list) else value
    if kind == "typography":
        family = value["fontFamily"][0] if isinstance(value["fontFamily"], list) else value["fontFamily"]
        size = px(value["fontSize"])
        weight = value.get("fontWeight", 400)
        face = next((f for f in (fonts or {}).get("fonts", []) if (f["family"], f["weight"], f["style"])
                     == (family, weight, value.get("fontStyle", "normal"))), None)
        line = value.get("lineHeight", 1)
        result = {
            "fontFamily": Path(face["file"]).stem if face else family,
            "fontSize": number(size),
            "fontWeight": weight,
            "lineHeight": number(px(line) if isinstance(line, dict) else line * size),
        }
        if "letterSpacing" in value:
            result["letterSpacing"] = number(px(value["letterSpacing"]))
        return result
    if kind == "shadow":
        layers = [
            {
                "color": hex_colour(*rgba(layer["color"])),
                **{k: number(px(layer[k])) for k in ("offsetX", "offsetY", "blur", "spread")},
                **({"inset": True} if layer.get("inset") else {}),
            }
            for layer in (value if isinstance(value, list) else [value])
        ]
        return layers if isinstance(value, list) else layers[0]
    if kind == "border":
        return {"color": hex_colour(*rgba(value["color"])), "width": number(px(value["width"])),
                "style": value["style"]}
    if kind == "gradient":
        return [{"color": hex_colour(*rgba(stop["color"])), "position": number(stop["position"])}
                for stop in value]
    if kind == "transition":
        return {"duration": number(ms(value["duration"])), "delay": number(ms(value["delay"])),
                "timingFunction": value["timingFunction"]}
    return value  # number, fontWeight, cubicBezier (an array), string and the rest


def build_ts(resolved, fonts):
    modifiers = {n: {"contexts": m["contexts"], "default": m["default"]}
                 for n, m in resolved["modifiers"].items()}
    permutations = [
        {"input": p["input"], "tokens": {camel(i): flat(t, fonts)
                                         for i, t in p["tokens"].items()}}
        for p in resolved["permutations"]
    ]
    listed = json.dumps(permutations, indent=2, ensure_ascii=False)
    notes = {camel(i): note for i, note in deprecations(resolved).items()}
    if notes:  # a JSDoc @deprecated before each deprecated key of a permutation's tokens
        listed = re.sub(r'^      "([^"]+)": ',
                        lambda m: (f"      /** @deprecated {notes[m[1]]} */\n".replace("  */", " */")
                                   if m[1] in notes else "") + m[0],
                        listed, flags=re.M)
    return "\n".join([
        "// Generated by tools/ds.py of openconventions/design-system-base. Do not edit.",
        "// Flat values per permutation: numbers without units (px, ms), hex colours (#rrggbbaa",
        "// when translucent), absolute line heights.",
        "",
        f"export const modifiers = {json.dumps(modifiers, indent=2)} as const;",
        "",
        "export type Input = {",
        '  -readonly [M in keyof typeof modifiers]?: (typeof modifiers)[M]["contexts"][number];',
        "};",
        "",
        f"export const permutations = {listed} as const;",
        "",
        'export type Tokens = (typeof permutations)[number]["tokens"];',
        "",
        "/** The tokens of one permutation; modifiers left out take their default context. */",
        "export function tokens(input: Input = {}): Tokens {",
        "  const wanted: Record<string, string> = Object.fromEntries(",
        "    Object.entries(modifiers).map(([name, m]) => [name, input[name as keyof Input] ?? m.default]),",
        "  );",
        "  const found = permutations.find((p) =>",
        "    Object.entries(p.input).every(([name, context]) => wanted[name] === context),",
        "  );",
        "  if (!found) throw new Error(`No permutation for ${JSON.stringify(input)}`);",
        "  return found.tokens;",
        "}",
        "",
    ])


GENERIC_FAMILIES = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui",
                    "ui-serif", "ui-sans-serif", "ui-monospace", "ui-rounded", "math"}
FONT_FORMATS = {".woff2": "woff2", ".woff": "woff", ".ttf": "truetype", ".otf": "opentype"}


def css_string(text):
    """A quoted CSS string, safe inside a <style> element and an HTML attribute: quotes,
    backslashes, control characters and <, >, & are written as CSS escapes."""
    return '"' + "".join(
        f"\\{ord(c):x} " if c in '"\\<>&\'' or ord(c) < 0x20 or ord(c) == 0x7F else c
        for c in text
    ) + '"'


def font_faces(fonts, prefix):
    """@font-face rules for the shipped fonts, their files at prefix + file inside the release.
    Style and weight are checked in font_problems; family and file are escaped."""
    return [
        f'@font-face{{font-family:{css_string(f["family"])};font-style:{f["style"]};'
        f'font-weight:{f["weight"]};font-display:swap;src:url({css_string(prefix + f["file"])}) '
        f'format("{FONT_FORMATS.get(Path(f["file"]).suffix, "woff2")}")'
        + (f';unicode-range:{f["unicodeRange"]}' if "unicodeRange" in f else "") + "}"
        for f in (fonts or {}).get("fonts", [])
    ]


def build_catalog(config, version, resolved, report, fonts):
    """A static page: colour roles per permutation, the contrast matrix and the type specimen in
    the brand fonts the release ships."""
    e = html.escape
    title = config.get("name", config["release"])
    perms = resolved["permutations"]
    default = {n: m["default"] for n, m in resolved["modifiers"].items()}
    out = [
        "<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(title)} {e(version)}</title>",
        "<style>",
        *font_faces(fonts, "../"),
        "body{margin:0;padding:24px;font:15px/1.5 system-ui,sans-serif;color:#1a1a1a;background:#fff}",
        "h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:32px 0 8px}",
        "section{border:1px solid #8884;border-radius:8px;padding:16px;margin:16px 0}",
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px}",
        ".swatch{display:flex;gap:8px;align-items:center;font-size:13px}",
        ".chip{flex:none;width:40px;height:40px;border-radius:6px;box-shadow:inset 0 0 0 1px #8888}",
        "table{border-collapse:collapse;font-size:13px}th,td{padding:6px 8px;text-align:left;"
        "border-bottom:1px solid #ddd;vertical-align:top}th[scope=row]{font-weight:400}",
        ".sample{display:inline-block;padding:2px 8px;border-radius:4px;margin-right:6px;font-weight:600}",
        ".fail{color:#b00020;font-weight:700}code{font-size:12px}",
        "</style>", "</head>", "<body>",
        f"<h1>{e(title)}</h1>",
        f"<p>Version {e(version)} · contrast level {e(report['level'])} · "
        f"{len(perms)} permutation(s). Generated by tools/ds.py.</p>",
        "<h2>Colour roles</h2>",
    ]
    for p in perms:
        tokens = p["tokens"]
        surface = flat(tokens["surface.default"], None) if "surface.default" in tokens else "#fff"
        text = flat(tokens["content.default"], None) if "content.default" in tokens else "#000"
        out.append(f'<section style="background:{surface};color:{text}">')
        out.append(f"<h3>{e(label(p['input']))}</h3>")
        out.append('<div class="grid">')
        for token_id, token in tokens.items():
            if token["$type"] != "color":
                continue
            rgb, alpha = rgba(token["$value"])
            shown = "rgba(" + ",".join(str(round(c * 255)) for c in rgb) + f",{number(alpha)})"
            note = f" · {round(alpha * 100)} %" if alpha < 1 else ""
            out.append(
                f'<div class="swatch"><span class="chip" style="background:{shown}"></span>'
                f"<span><code>{e(token_id)}</code><br>{hex_colour(rgb)}{note}</span></div>"
            )
        out += ["</div>", "</section>"]
    column = lambda text: f'<th scope="col">{e(text)}</th>'
    out += ["<h2>Contrast</h2>", "<table>",
            f"<tr>{''.join(map(column, ['Pair', 'Kind', *(label(p['input']) for p in perms)]))}</tr>"]
    for pair in report["pairs"]:
        cells = []
        for p, result in zip(perms, pair["permutations"]):
            fg, bg = (hex_colour(*c) for c in pair_colours(p["tokens"], pair))
            mark = "" if result["pass"] else ' class="fail"'
            cells.append(
                f'<td><span class="sample" style="color:{fg};background:{bg}">Aa</span>'
                f"<span{mark}>{result['ratio']}</span></td>"
            )
        out.append(
            f"<tr><th scope=\"row\"><code>{e(pair['foreground'])}</code> on "
            f"<code>{e(pair['background'])}</code></th><td>{e(pair['kind'])} ≥ {pair['minimum']}</td>{''.join(cells)}</tr>"
        )
    out += ["</table>", "<h2>Type</h2>", f"<p>Default permutation: {e(label(default))}.</p>", "<table>"]
    tokens = next(p["tokens"] for p in perms if p["input"] == default)
    styles = [(i, t) for i, t in tokens.items() if t["$type"] == "typography"]
    for token_id, token in sorted(styles, key=lambda s: -magnitude(s[1])):
        t = flat(token, None)
        families = token["$value"]["fontFamily"]
        families = families if isinstance(families, list) else [families]
        family = ", ".join(f if f in GENERIC_FAMILIES else css_string(f) for f in families)
        weight = t["fontWeight"] if weight_ok(t["fontWeight"]) else 400
        style = (f"font-family:{family};font-size:{t['fontSize']}px;"
                 f"font-weight:{weight};line-height:{t['lineHeight']}px")
        out.append(
            f"<tr><th scope=\"row\"><code>{e(token_id)}</code><br>{t['fontSize']}/{t['lineHeight']} · "
            f'{e(str(t["fontWeight"]))}</th><td style="{e(style)}">The quick brown fox jumps over '
            "the lazy dog</td></tr>"
        )
    out += ["</table>", "</body>", "</html>", ""]
    return "\n".join(out)


def design_version(ds_dir):
    """The release version: the SemVer in the VERSION file next to design-system.json."""
    path = ds_dir / "VERSION"
    if path.is_symlink():
        raise Failure([Finding("VERSION", "is a symbolic link", OWN_FILE)])
    if not path.is_file():
        raise Failure([Finding("VERSION", f"no VERSION file next to {CONFIG}", f"write the "
                               f"release version, such as 0.1.0, into {path}")])
    version = path.read_text(encoding="utf-8").strip()
    if not SEMVER.fullmatch(version):
        raise Failure([Finding("VERSION", f"{version!r} is not a semantic version "
                               "(MAJOR.MINOR.PATCH)", "write a semantic version such as 0.1.0 "
                               "into VERSION")])
    return version


CHANGELOG = "CHANGELOG.md"  # Keep a Changelog 1.1.0, next to VERSION


def changelog_entry(ds_dir, version):
    """The section of `version` in CHANGELOG.md next to VERSION (spec/releases.md of common: the
    release notes of a version are its section of the changelog)."""
    path = ds_dir / CHANGELOG
    if not path.is_file():
        raise Failure([Finding(CHANGELOG, f"no {CHANGELOG} next to VERSION", f"add {CHANGELOG} "
                               f"(Keep a Changelog 1.1.0) with a section ## [{version}] for the "
                               "release in VERSION")])
    section = oc_tools.changelog_section(path.read_text(encoding="utf-8"), version)
    if section is None:
        raise Failure([Finding(CHANGELOG, f"has no entry for VERSION {version}", f"add a section "
                               f"## [{version}] to {CHANGELOG} with the changes of the release, "
                               "or set VERSION to the release it describes")])
    return section


breaking = oc_tools.breaking  # a higher major, or a higher minor below 1.0.0


def released(release):
    """What products use of a design-system release: its name and version, the tokens as {token:
    {"types", "deprecated"}}, the modifiers, the files and the prefix of the CSS variables (None
    without the css output), which css/tokens.css itself shows, also in an older release."""
    data, manifest = read_json(release / OUTPUTS["json"]), read_json(release / oc_release.MANIFEST)
    tokens = {}
    for permutation in data["permutations"]:
        for token_id, token in permutation["tokens"].items():
            entry = tokens.setdefault(token_id, {"types": set(), "deprecated": False})
            entry["types"].add(token["$type"])
            entry["deprecated"] |= bool(token.get("$deprecated"))
    css = release / OUTPUTS["css"]
    prefix = re.search(r"^\s*--([a-z][a-z0-9]*)-", css.read_text(encoding="utf-8"), re.M) if css.is_file() else None
    return {"name": manifest["name"], "version": data["version"], "tokens": tokens, "modifiers": data["modifiers"],
            "files": set(manifest["files"]), "prefix": prefix and prefix[1]}


def breaking_changes(before, after):
    """What breaks products besides a removed token, each as (where, what happened, what to keep).
    Licence texts may go: they follow the licences of the files."""
    changes = []
    if before["name"] != after["name"]:
        changes.append(("release", f"renamed from {before['name']} to {after['name']}", "the name of the release"))
    if before["prefix"] and after["prefix"] and before["prefix"] != after["prefix"]:
        changes.append(("cssPrefix", f"every CSS variable renamed from --{before['prefix']}-… to "
                        f"--{after['prefix']}-…", f"cssPrefix {before['prefix']}"))
    for name, modifier in before["modifiers"].items():
        now = after["modifiers"].get(name)
        if now is None:
            changes.append((f"modifier {name}", "removed", "the modifier"))
            continue
        changes += [(f"modifier {name}", f"context {context} removed", "the context")
                    for context in modifier["contexts"] if context not in now["contexts"]]
        if modifier["default"] in now["contexts"] and modifier["default"] != now["default"]:
            changes.append((f"modifier {name}", f"default changed from {modifier['default']} to {now['default']}",
                            f"the default {modifier['default']}"))
    for token_id in sorted(set(before["tokens"]) & set(after["tokens"])):
        old, new = (sorted(release["tokens"][token_id]["types"]) for release in (before, after))
        if old != new:
            changes.append((token_id, f"$type changed from {', '.join(old)} to {', '.join(new)}",
                            f"the $type {', '.join(old)}"))
    changes += [(file, "file removed from the release", "the file, or the output that writes it")
                for file in sorted(before["files"] - after["files"]) if not file.endswith(".txt")]
    return changes


def read_names(path):
    """A name map for a first migration: a JSON object {old name: new token}, the old name a
    token of the previous release or a CSS variable of the time before (`--brand-blue`)."""
    try:
        names = read_json(path)
    except (OSError, ValueError) as error:
        raise Usage(f"--since {path}: no name map ({error})")
    if not (isinstance(names, dict) and names and all(
            (new is None or isinstance(new, str) and new) and re.fullmatch(r"\S+", old)
            for old, new in names.items())):
        raise Usage(f"--since {path}: a name map is a JSON object of old names (a token or a CSS "
                    "variable such as --brand-blue, without spaces) and the new tokens they became, "
                    "or null for a name that has no token any more")
    return names


def since_sources(paths):
    """The previous release (a folder) and the name map (a .json file) of --since, each at most
    once."""
    previous, names = None, None
    for path in paths:
        if path.is_dir() and previous is None:
            previous = path
        elif path.is_file() and path.suffix == ".json" and names is None:
            names = read_names(path)
        else:
            raise Usage(f"--since {path}: give one previous release (a folder) and at most one "
                        "name map (a .json file)")
    return previous, names


def mentions(line, name):
    """Whether a line names `name` as a whole, not as a part of a longer name."""
    return re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w-]|\.\w)", line) is not None


def since_problems(previous, names, fresh, ds_dir):
    """Tokens of the previous release that the new one removes without a breaking version or
    without an earlier `$deprecated`, and its other breaking changes without a breaking version
    (breaking_changes); a breaking version needs migration notes in CHANGELOG.md.
    A name map {old name: new token} marks names as renamed, not removed: each new token must
    exist, and the section Migration of the entry names each old name with its new token on one
    line."""
    names = names or {}
    now = released(fresh)
    after, new = now["tokens"], now["version"]
    problems = [Finding(f"--since: {old}", f"is mapped to {token}, which this release does not "
                        "have", f"map {old} to a token of this release in the name map, or to null "
                        "if it has none any more")
                for old, token in sorted(names.items()) if token is not None and token not in after]
    major = False
    if previous is not None:
        try:
            differing = oc_release.verify(previous)
            if differing:
                raise ValueError(f"it differs from its manifest: {differing[0]}")
            then = released(previous)
            before, old = then["tokens"], then["version"]
            if not SEMVER.fullmatch(old):
                raise ValueError(f"version {old!r} is not a semantic version")
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise Usage(f"--since {previous}: no unchanged design-system release with json/tokens.json "
                        f"({error})")
        major = breaking(old, new)
        if not major:
            problems += [Finding(where, f"{change} since {old} without a major version", f"keep {what}, or raise "
                                 "the major version in VERSION")
                         for where, change, what in breaking_changes(then, now)]
        for token_id in sorted(set(before) - set(after)):
            if token_id in names:
                if not major:
                    problems.append(Finding(token_id, f"renamed to {names[token_id]} since {old} "
                                            "without a major version", "raise the major version "
                                            f"in VERSION, or keep {token_id} with $deprecated "
                                            "until the next major version"))
            elif not major:
                problems.append(Finding(token_id, f"removed since {old} without a major version",
                                        f"keep {token_id} with $deprecated until the next major "
                                        "version, or raise the major version in VERSION"))
            elif not before[token_id]["deprecated"]:
                problems.append(Finding(token_id, f"removed without a $deprecated in {old}", f"keep "
                                        f"{token_id} with $deprecated for at least one minor "
                                        "release before a major version removes it"))
    entry = changelog_entry(ds_dir, new).splitlines()
    start = next((n for n, line in enumerate(entry) if re.match(r"###? .*\bMigration\b", line,
                                                                 flags=re.I)), None)
    if start is None:
        if major:
            problems.append(Finding(CHANGELOG, f"the entry of {new} has no migration notes, which "
                                    f"a major version after {old} needs", f"add a section ### "
                                    f"Migration to the entry of {new} in {CHANGELOG}: what "
                                    "products change"))
        elif names:
            notify(Finding(CHANGELOG, f"the entry of {new} has no migration notes for the name map",
                           f"add a section ### Migration to the entry of {new} in {CHANGELOG} "
                           "with one line per old name and its new token", level="warning"))
        return problems
    end = next((n for n in range(start + 1, len(entry)) if entry[n].startswith("#")), len(entry))
    section = entry[start + 1 : end]
    for old, token in sorted(names.items()):
        if any(mentions(line, old) and (token is None or mentions(line, token)) for line in section):
            continue
        line = f"`- {old} → {token}`" if token else f"`- {old}: no token any more, <why>`"
        notify(Finding(CHANGELOG, f"the section Migration of {new} does not name {old}"
                       + (f" with {token} on one line" if token else ""), f"add a line such as "
                       f"{line} to the section Migration of {new} in {CHANGELOG}", level="warning"))
    return problems


def base_version():
    return oc_tools.release_version(BASE)


def build_dist(ds_dir, dist, workdir):
    config, version, resolved, report, fonts, brand = analyse(ds_dir, workdir, release=True)
    outputs = set(config["outputs"])
    tokens = {
        "name": config["release"], "version": version,
        "modifiers": resolved["modifiers"],
        "systemSettings": settings_of(config, resolved["modifiers"]),
        "permutations": resolved["permutations"],
    }
    write(dist / OUTPUTS["json"], dumps(tokens))
    write(dist / OUTPUTS["contrast"], dumps(report))
    if fonts:  # the shipped font files and licence texts, at their paths in the brand release
        write(dist / "json" / "fonts.json", dumps(fonts))
        write(dist / "css" / "fonts.css", "\n".join(font_faces(fonts, "../")) + "\n")
        files = {f["file"] for f in fonts["fonts"]} | {font_licence_text(f) for f in fonts["fonts"]}
        for file in sorted(files):
            (dist / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(brand["dir"] / file, dist / file)
        # The brand's redistribution terms travel with its files.
        write(dist / "brand" / "RIGHTS.md", (brand["dir"] / "RIGHTS.md").read_text(encoding="utf-8"))
    # Licences travel with the release: the texts in LICENSES/ and REUSE.toml (spec/outputs.md).
    licences = {config["licence"]: licence_text(ds_dir, config)}
    if fonts:  # brand/RIGHTS.md keeps the brand's licence
        licence = fonts["brand"]["licence"]
        licences.setdefault(licence, brand["dir"] / "LICENSES" / f"{licence}.txt")
    for font in (fonts or {}).get("fonts", []):  # the general text, else the one of the font
        general = brand["dir"] / "LICENSES" / f"{font['licence']}.txt"
        licences.setdefault(font["licence"], general if general.is_file() else
                            brand["dir"] / font_licence_text(font))
    for licence, text in sorted(licences.items()):
        (dist / "LICENSES").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(text, dist / "LICENSES" / f"{licence}.txt")
    write(dist / "REUSE.toml", reuse_toml(config, fonts))
    if "css" in outputs:
        css = build_css(ds_dir, config, resolved, node_modules(ds_dir), workdir)
        write(dist / OUTPUTS["css"], css)
    if "ts" in outputs:
        write(dist / OUTPUTS["ts"], build_ts(resolved, fonts))
    if "catalog" in outputs:
        write(dist / OUTPUTS["catalog"], build_catalog(config, version, resolved, report, fonts))
    standard = {"name": STANDARD, "version": base_version()}
    manifest = oc_release.write_manifest(dist, config["release"], version, standard=standard)
    problems = manifest_problems(manifest)
    if problems:
        raise Failure(problems)
    oc_release.write_sha256sums(dist)


def added_files(out):
    """The files of an earlier release's folder that its manifest does not list: somebody put them
    there, and a build would delete them. Files that a file manager writes do not count."""
    if not (out / oc_release.MANIFEST).is_file():
        return []
    listed = {*read_json(out / oc_release.MANIFEST).get("files", {}), oc_release.MANIFEST, oc_release.SUMS}
    return sorted(rel for path in out.rglob("*") if path.is_symlink() or not path.is_dir()
                  if (rel := path.relative_to(out).as_posix()) not in listed
                  and path.name not in (".DS_Store", "Thumbs.db"))


def out_problem(ds_dir, config, out):
    """Why build may not write to out: a foreign folder (oc_release.replace_problem), or a folder
    that is, contains or lies inside the design system's sources, the brand release or the base."""
    problem = oc_release.replace_problem(out, config["release"])
    if problem:
        return Finding(out, problem, "pass --out to a missing or empty folder, or to an earlier "
                       "release of this design system")
    elsewhere = "pass --out to a folder outside the sources, the brand release and the base"
    resolver = resolver_path(ds_dir, config)
    files = [ds_dir / CONFIG, ds_dir / "VERSION", ds_dir / EXTENSIONS, resolver]
    if "licence" in config:
        files.append(licence_text(ds_dir, config))
    if resolver.is_file():
        found = resolver_files(resolver)
        files += [f for key in ("sets", "modifiers") for paths in found[key].values() for f in paths]
    folders = {f.parent for f in files} - {ds_dir} | {BASE}
    if "brand" in config:
        folders.add((ds_dir / config["brand"]).resolve())
    for file in files:
        if out == file or file.is_relative_to(out):
            return Finding(out, f"is or contains the source {shown(file)}; refusing to build there",
                           elsewhere)
    for folder in sorted(folders):
        if out == folder or folder.is_relative_to(out) or out.is_relative_to(folder):
            return Finding(out, f"is, contains or lies inside {shown(folder)}; refusing to build there",
                           elsewhere)
    added = added_files(out)
    if added:
        return Finding(out, f"holds files that are no part of the release and would be lost: {', '.join(added[:5])}"
                       + (", …" if len(added) > 5 else ""), "move these files out of the folder, or delete them")
    return None


def differences(expected, actual):
    missing, stray, differing = oc_tools.compare_trees(expected, actual)
    again = f"run `ds.py build` again and commit {actual.name}/"
    problems = [Finding(f"{actual}/{f}", "missing", again) for f in missing]
    problems += [Finding(f"{actual}/{f}", "not produced by the build", f"{again}; move a file that somebody put "
                         "there out first") for f in stray]
    problems += [Finding(f"{actual}/{f}", "differs from a fresh build", again) for f in differing]
    return problems


# --- init ---------------------------------------------------------------------------------------

PLACEHOLDER = "Placeholder written by ds.py init"
HANDBOOK_PLACEHOLDER = "PLACEHOLDER written by handbook.py init"  # a licence text that init-repository wrote
# What a folder may hold before `init`: version control, vendored releases with vendir's files, the
# Terrazzo installation; in design/ of a product also the embedded brand and the VERSION and CHANGELOG.md
# it shares.
INIT_IGNORED = {".git", "external", "vendir.yml", "vendir.lock.yml", DS_TOOLS}
INIT_IGNORED_EMBEDDED = {"brand", "VERSION", CHANGELOG}
# The semantic colour tokens of a new design system: (token, source, description). A source
# `color.…` is read per context; the brand roles (spec/colour.md of brand-base) come with their
# own contrast checks, the starter colours of `init` (color.<intent> and color.divider) are
# computed against the brand's background of each context.
INIT_TOKENS = [
    ("surface.default", "color.context.{context}.background",
     "Default surface: the background of the brand context"),
    ("content.default", "color.role.{context}.text", "Default text"),
    ("content.on-brand", "color.role.{context}.on-brand", "Text and icons on the brand fill"),
    ("content.on-action", "color.role.{context}.on-brand", "Text and icons on the action fill"),
    ("brand.default", "color.role.{context}.brand", "The identity colour as a fill"),
    ("brand.text", "color.role.{context}.brand-text", "The identity colour as text"),
    ("action.default", "color.role.{context}.brand", "Fill of the main controls"),
    ("action.text", "color.role.{context}.brand-text",
     "Controls drawn as text, such as links in running text"),
    ("border.default", "color.divider.{context}", "Dividers"),
    ("border.focus", "color.role.{context}.focus", "Focus indicator"),
    ("info.text", "color.info.{context}", "Informational text"),
    ("success.text", "color.success.{context}", "Text of a success"),
    ("warning.text", "color.warning.{context}", "Text of a warning"),
    ("danger.text", "color.danger.{context}", "Text of an error or a destructive action"),
]
INIT_PAIRS = [
    {"foreground": "content.default", "background": "surface.default"},
    {"foreground": "brand.text", "background": "surface.default"},
    {"foreground": "action.text", "background": "surface.default"},
    {"foreground": "content.on-brand", "background": "brand.default"},
    {"foreground": "content.on-action", "background": "action.default"},
    {"foreground": "border.focus", "background": "surface.default", "kind": "non-text"},
    {"foreground": "info.text", "background": "surface.default"},
    {"foreground": "success.text", "background": "surface.default"},
    {"foreground": "warning.text", "background": "surface.default"},
    {"foreground": "danger.text", "background": "surface.default"},
]
INIT_HUES = {"info": 210, "success": 140, "warning": 30, "danger": 0}  # of the starter colours
STARTER = "Starter value of ds.py init; change it to the organisation's"
dim = lambda value, unit="px": {"value": value, "unit": unit}
# The other core contents of spec/contents.md, as starter values (font.body comes from the
# brand's fonts).
INIT_STARTERS = {
    "space": {"$type": "dimension", **{str(n): {"$value": dim(4 * n), "$description":
                                                f"Space step {n}"} for n in (0, 1, 2, 3, 4, 6, 8)}},
    "size": {"target-min": {"$type": "dimension", "$value": dim(24),
                            "$description": "Minimum target size (WCAG 2.2: 24 px)"}},
    "radius": {"control": {"$type": "dimension", "$value": dim(4),
                           "$description": "Radius of controls"}},
    "focus": {"$type": "dimension",
              "width": {"$value": dim(2), "$description": "Width of the focus indicator"},
              "offset": {"$value": dim(2), "$description": "Offset of the focus indicator"}},
    "duration": {"$type": "duration",
                 "fast": {"$value": dim(120, "ms"), "$description": "Small changes"},
                 "base": {"$value": dim(200, "ms"), "$description": "Default transitions"}},
    "easing": {"standard": {"$type": "cubicBezier", "$value": [0.2, 0, 0, 1],
                            "$description": "Default easing"}},
    "text": {"body": {"$type": "typography", "$description": "Body text", "$value": {
        "fontFamily": "{font.body}", "fontSize": dim(16), "fontWeight": 400, "lineHeight": 1.5,
        "letterSpacing": dim(0)}}},
}


Usage = oc_tools.UsageError  # a usage error: exit code 2; `where` names the command, such as `ds.py init`


def posix_relpath(path, start):
    return Path(os.path.relpath(path, start)).as_posix()


def init_brand(ds_dir, embedded, brand_arg, dark):
    """The vendored brand release `init` builds on: its folder, its manifest and the contexts the design
    system takes, light and, only when asked for with dark, dark."""
    default = ds_dir.parent / "dist" / "brand" if embedded else ds_dir / "external" / "brand"
    root = Path(brand_arg).resolve() if brand_arg else default
    if not (root / oc_release.MANIFEST).is_file():
        where = "--brand" if brand_arg else posix_relpath(root, Path.cwd())
        hint = ("build the embedded brand first, into dist/brand/ of the product"
                if embedded and not brand_arg else
                "vendor the brand release (the dist/ of a brand-base tag) first, into external/brand/ "
                "of the design system, or pass its folder with --brand")
        raise Failure([Finding(where, f"no brand release in {shown(root)}", hint)], code=2)
    problems, manifest = brand_release_problems(root)
    if not problems:
        problems = font_problems(manifest)
    if problems:
        raise Failure(located(root, brand_hint(problems, manifest)))
    try:
        tokens = read_json(root / "tokens" / "tokens.json")
        colour = tokens["color"]
        has_dark = "dark" in colour["context"]
        contexts = [c for c in ("light", "dark") if c in colour["context"] and (dark or c == "light")]
    except (OSError, ValueError, KeyError, TypeError):
        raise Failure([Finding(root, "has no tokens/tokens.json with color.context",
                               FIX_BRAND)])
    roles = {s.rpartition(".")[2] for _, s, _ in INIT_TOKENS if s.startswith("color.role.")}
    problems = []
    if "light" not in contexts:
        problems.append(Finding(root, "has no light context", FIX_BRAND))
    if dark and not has_dark:
        problems.append(Finding("--dark", "the brand has no dark context to read",
                                "add the context dark to the brand first, or leave --dark out"))
    for context in contexts:
        have = set(colour.get("role", {}).get(context, {}))
        if "background" not in colour["context"][context] or roles - have:
            missing = sorted(roles - have) or ["background"]
            problems.append(Finding(root, f"context {context} lacks {', '.join(missing)}",
                                    FIX_BRAND))
    if problems:
        raise Failure(problems)
    try:
        primitives = starter_primitives(tokens, contexts)
    except (KeyError, TypeError, ValueError) as error:
        raise Failure([Finding(root, f"a background or text role is no sRGB colour: {error}",
                               FIX_BRAND)])
    if has_dark and not dark:
        notify(Finding("colorScheme", "light only, although the brand has a dark context; a page that "
                       "also loads the brand's tokens/brand.css sets data-theme=\"light\", or a dark "
                       "system setting gives it the brand's dark roles", "for a dark scheme, run init "
                       "with --dark in an empty folder, or add the context dark to the modifier "
                       "colorScheme", level="warning"))
    return root, manifest, contexts, primitives


def merged(tree, other):
    """Two token trees as one; groups in both are merged."""
    for key, value in other.items():
        if isinstance(value, dict) and isinstance(tree.get(key), dict):
            merged(tree[key], value)
        else:
            tree[key] = value
    return tree


def colour_tokens(context, descriptions):
    """The semantic colour tokens of INIT_TOKENS for one context."""
    tree = {}
    for token_id, source, description in INIT_TOKENS:
        group, name = token_id.split(".")
        tree.setdefault(group, {"$type": "color"})[name] = {
            "$value": "{" + source.format(context=context) + "}",
            **({"$description": description} if descriptions else {})}
    return tree


def brand_colour(tokens, value):
    """The sRGB components of a brand colour, following its references in the brand's tokens."""
    for _ in range(16):
        if not (isinstance(value, str) and value.startswith("{") and value.endswith("}")):
            break
        node = tokens
        for part in value[1:-1].split("."):
            node = node[part]
        value = node["$value"]
    return rgba(value)[0]


def starter_text(hue, background):
    """A colour of `hue` that reaches 4.5 : 1 as text on `background`: the lightest that does on
    a light background, the darkest on a dark one (black or white at the latest)."""
    light = luminance(background) > 0.18
    for lightness in range(45, -1, -5) if light else range(55, 101, 5):
        rgb = [round(c * 255) / 255 for c in colorsys.hls_to_rgb(hue / 360, lightness / 100, 0.75)]
        if ratio(rgb, background) >= THRESHOLDS["AA"]["text"]:
            return rgb
    return [0.0] * 3 if light else [1.0] * 3


def starter_primitives(tokens, contexts):
    """The starter colours of init per context: a text colour per intent and a divider, the brand
    text at 30 % over the background."""
    def value(rgb, description):
        return {"$value": {"colorSpace": "srgb", "components": [round(c, 4) for c in rgb],
                           "hex": hex_colour(rgb)}, "$description": f"{description}. {STARTER}."}
    colour = {"$type": "color"}
    for context in contexts:
        background = brand_colour(tokens, tokens["color"]["context"][context]["background"]["$value"])
        text = brand_colour(tokens, tokens["color"]["role"][context]["text"]["$value"])
        for intent, hue in INIT_HUES.items():
            colour.setdefault(intent, {})[context] = value(
                starter_text(hue, background), f"Text colour of {intent} in {context}")
        divider = [round(c * 255) / 255 for c in over((text, 0.3), (background, 1.0))[0]]
        colour.setdefault("divider", {})[context] = value(divider, f"Dividers in {context}")
    return colour


def starter_tokens(manifest):
    """The semantic tokens of init besides the colours: starter values of the other required
    contents, the family of font.body from the brand's fonts."""
    font = next((f for f in manifest.get("fonts", []) if f.get("redistribute", True) is not False),
                None)
    # A CSS list of families; a token holds the names, and the outputs quote them again.
    fallback = [f.strip().strip("\"'") for f in re.findall(
        r"""\s*(?:"[^"]*"|'[^']*'|[^,\s][^,]*)""", str((font or {}).get("fallback", "")))]
    family = [font["family"]] + (fallback or ["system-ui", "sans-serif"]) if font else [
        "system-ui", "sans-serif"]
    tokens = json.loads(json.dumps(INIT_STARTERS))
    tokens["font"] = {"body": {"$type": "fontFamily", "$value": family,
                               "$description": "Body text, in the brand's typeface"}}
    tokens["border"] = {"width": {"$type": "dimension", "$value": dim(1),
                                  "$description": "Width of borders"}}
    return tokens


def licence_placeholder(licence):
    if oc_tools.own_terms(licence):
        return (f"{PLACEHOLDER}: replace this file with the terms of {licence}, the licence of "
                "this design system's release.\n")
    return (f"{PLACEHOLDER}: replace this file with the official text of {licence} "
            f"({oc_tools.spdx_url(licence)}), for example with "
            f"`reuse download {licence}`.\n")


def init_changelog(ds_dir):
    """CHANGELOG.md of a new design system, with an entry for its VERSION (the one already in
    design/ of a product with an embedded brand, else 0.1.0)."""
    version = "0.1.0"
    if (ds_dir / "VERSION").is_file():
        found = (ds_dir / "VERSION").read_text(encoding="utf-8").strip()
        version = found if SEMVER.fullmatch(found) else version
    return (
        "# Changelog\n\n"
        "All notable changes to this design system are documented here. The format follows\n"
        "[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow\n"
        "[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). Every major version has\n"
        "a section Migration that says what products change.\n\n"
        "## [Unreleased]\n\n"
        f"## [{version}]\n\n"
        "### Added\n\n"
        "- The design system: semantic colour tokens read from the roles of the brand release,\n"
        "  and starter values for the other core contents (spec/contents.md of\n"
        "  design-system-base).\n")


def init_agents(repository, design, name):
    """Writes AGENTS.md with a section Commands for the design system, or appends the section to
    an AGENTS.md without one; returns whether it wrote. `design` is design/ of a product for an
    embedded design system, else None."""
    target = posix_relpath(design, repository) if design else "."
    base = (posix_relpath(BASE, repository) if BASE.is_relative_to(repository)
            else "external/design-system-base")
    tool = f"python3 {base}/tools/ds.py"
    section = "\n".join([
        "## Commands",
        "",
        f"- `{tool} install {target}` – installs the pinned Terrazzo into `.ds-tools/` (once; needs",
        "  network).",
        f"- `{tool} check {target}` – checks the design system.",
        f"- `{tool} build {target}` – builds the release into "
        + ("`dist/design-system/`." if design else "`dist/`."),
        f"- `{tool} build {target} --check` – checks that the built release is up to date.",
        f"- `{tool} build {target} --since <previous dist>` – before a release: names what breaks products",
        "  without a major version, compared with the `dist/` of the last release.",
        *([] if design else ["- `scripts/release` – makes the release of the version in `VERSION`; "
                             "`--dry-run` tries it, and", "  only `--publish` pushes and publishes."]),
    ]) + "\n"
    agents = repository / "AGENTS.md"
    if agents.is_symlink():
        notify(Finding(agents, "is a symbolic link and was left as it is", f"add `{tool} check {target}` and `{tool} "
                       f"build {target}` to the file it names", level="note"))
        return False
    if not agents.is_file():
        write(agents, f"# AGENTS.md – {repository.name}\n\n{name}: semantic tokens on the brand "
              "release, built with design-system-base.\n\n" + section)
        return True
    text = agents.read_text(encoding="utf-8")
    if re.search(r"^## Commands\s*$", text, flags=re.M):
        if "ds.py" not in text:
            notify(Finding(agents, "has a section Commands without the commands of ds.py",
                           f"add `{tool} check {target}` and `{tool} build {target}` to the "
                           "section Commands of AGENTS.md", level="note"))
        return False
    with agents.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(("" if text.endswith("\n") else "\n") + "\n" + section)
    return True


def init(ds_dir, embedded=False, release=None, name=None, brand=None, licence=None,
         copyright=None, force=False, dark=False):
    """Writes a minimal design system into ds_dir that `check` and `build` pass at once against
    the vendored brand release; never replaces a file. Returns (written, kept) paths."""
    if embedded and ds_dir.name != EMBEDDED_DIR:
        raise Usage(f"an embedded design system lives in {EMBEDDED_DIR}/ of its product: pass "
                    f"{ds_dir / EMBEDDED_DIR}, not {ds_dir}")
    if not licence or not LICENCE_ID.fullmatch(licence):
        raise Usage(f"--licence {licence!r} is not one SPDX licence identifier or LicenseRef-…")
    if ds_dir.exists() and not ds_dir.is_dir():
        raise Usage(f"{ds_dir} is not a folder")
    ignored = INIT_IGNORED | (INIT_IGNORED_EMBEDDED if embedded else set())
    present = sorted(p.name for p in ds_dir.iterdir() if p.name not in ignored) if ds_dir.is_dir() else []
    if present and not force:
        raise Failure([Finding(ds_dir, f"is not empty ({', '.join(present[:5])}"
                               + (", …" if len(present) > 5 else "") + ")",
                               "init a new or empty folder, or pass --force to add only the "
                               "missing files")])
    check_base()
    root, manifest, contexts, starters = init_brand(ds_dir, embedded, brand, dark)
    owner = manifest["name"].split("/")[0]
    if name and not release and RELEASE_NAME.fullmatch(name):
        raise Usage(f"--name is the display name; the name of the release is --release {name}")
    release = release or f"{owner}/{ds_dir.parent.name if embedded else 'design-system'}"
    if not RELEASE_NAME.fullmatch(release):
        raise Usage(f"--release {release!r} is not a release name <owner>/<repository>")
    name = name or f"{manifest['brand']['name']} design system"
    if not copyright_ok(copyright):
        raise Usage("--copyright must be one non-blank line, such as 2026 Example Co")
    slug = manifest["brand"]["slug"] if SEGMENT.fullmatch(manifest["brand"]["slug"]) else "tokens"
    src = ds_dir if embedded else ds_dir / "src"
    # Token files end in .tokens.json, as the DTCG format recommends; .json is accepted too.
    semantic, primitive = src / "semantic.tokens.json", src / "primitive.tokens.json"
    dark_file = src / "modes" / "dark.tokens.json"
    resolver = src / f"{slug}.resolver.json"
    repository = ds_dir.parent if embedded else ds_dir
    ref = lambda path: {"$ref": posix_relpath(path, resolver.parent)}
    resolver_data = {
        "name": name,
        "version": "2025.10",
        "description": "Modes of the design system; the default context of every modifier comes "
                       "first.",
        "sets": {
            "brand": {"sources": [ref(root / "tokens" / "tokens.json")]},
            "primitive": {"sources": [ref(primitive)]},
            "semantic": {"sources": [ref(semantic)]},
        },
        "modifiers": {"colorScheme": {
            "description": "Colour scheme, from the contexts of the brand",
            "contexts": {"light": [], **({"dark": [ref(dark_file)]} if dark else {})},
            "default": "light",
        }},
        "resolutionOrder": [{"$ref": "#/sets/brand"}, {"$ref": "#/sets/primitive"},
                            {"$ref": "#/sets/semantic"}, {"$ref": "#/modifiers/colorScheme"}],
    }
    config = {
        "$schema": "https://openconventions.github.io/design-system-base/schemas/v1/config.schema.json",
        "release": release,
        "name": name,
        "licence": licence,
        "copyright": copyright,
        "placement": "embedded" if embedded else "separate",
        "brand": posix_relpath(root, ds_dir) + "/",
        "resolver": posix_relpath(resolver, ds_dir),
        "contrast": {"level": "AA", "pairs": INIT_PAIRS},
        "outputs": ["json", "contrast", "css"],
    }
    schema = read_json(BASE / "schemas" / "v1" / "config.schema.json")
    assert not list(Draft202012Validator(schema).iter_errors(config)), "init writes a valid config"
    files = {
        ds_dir / CONFIG: dumps(config),
        ds_dir / "VERSION": "0.1.0\n",
        ds_dir / CHANGELOG: init_changelog(ds_dir),
        repository / ".gitattributes": oc_tools.GITATTRIBUTES,
        resolver: dumps(resolver_data),
        primitive: dumps({"$description": "Own primitives of the design system, such as a gray "
                                          "scale under color.gray; the brand's colours come from "
                                          "the brand release. The starter colours of ds.py init "
                                          "reach 4.5 : 1 on the brand's backgrounds.",
                          "color": starters}),
        semantic: dumps(merged(colour_tokens("light", True), starter_tokens(manifest))),
        ds_dir / EXTENSIONS: (
            "# Extensions\n\nOwn names (`x-…`) of this design system, one list item each with "
            "the reason the vocabulary\nof design-system-base does not cover it, for example\n"
            "`- x-loyalty: the colour of the loyalty programme, which no intent means`.\n\n"
            "None yet.\n"),
    }
    if dark:
        files[dark_file] = dumps(colour_tokens("dark", False))
    script = ds_dir / "scripts" / "release"  # an embedded design system is released with its product
    if not embedded:
        files[script] = oc_publish.script("external/design-system-base/tools/oc_publish.py",
                                          name)
    text = licence_text(ds_dir, {"licence": licence, "placement": config["placement"]})
    known = [BASE / "LICENSES" / f"{licence}.txt", root / "LICENSES" / f"{licence}.txt"]
    source = next((k for k in known if k.is_file()), None)
    files[text] = source.read_text(encoding="utf-8") if source else licence_placeholder(licence)
    if not source and not os.path.lexists(text):
        notify(Finding(posix_relpath(text, ds_dir), "is a placeholder", "replace it with the "
                       f"text of {licence}" + ("" if licence.startswith("LicenseRef-") else
                                               f" (`reuse download {licence}`)"), level="note"))
    # REUSE reads licence texts only in LICENSES/ of the repository: the brand release's, and the
    # base's when it is vendored there, are copied next to the design system's.
    releases = [root] + ([BASE] if (BASE / oc_release.MANIFEST).is_file()
                         and BASE.is_relative_to(repository) else [])
    for folder in releases:
        for path in sorted((folder / "LICENSES").glob("*.txt")):
            files.setdefault(repository / "LICENSES" / path.name, path.read_text(encoding="utf-8"))
    paths = "**" if not embedded else sorted(
        posix_relpath(f, ds_dir) for f in files if f.is_relative_to(ds_dir)) + [".gitignore", "REUSE.toml"]
    files[ds_dir / "REUSE.toml"] = oc_tools.reuse_toml(
        [oc_tools.reuse_annotation(paths, licence, copyright, precedence="closest", ascii=True)],
        "Licences of the design system (REUSE 3.3). Vendored releases and dist/ carry their own\n"
        "REUSE.toml, which lies closer to their files and wins.")
    # A link in the repository would lead what init writes to a place outside: a linked file counts as
    # present, a linked folder stops init before it writes anything.
    ignore = ds_dir / ".gitignore"
    links = {link for path in [*files, ignore] if (link := oc_tools.link_below(repository, path)) not in (None, path)}
    if links:
        raise Failure([Finding(link, "is a symbolic link; init writes nothing through it",
                               "replace the link with a folder, and run init again") for link in sorted(links)])
    written, kept = [], []
    for path, content in files.items():
        try:
            oc_tools.write_new(repository, path, content, executable=path == script)
            written.append(path)
        except FileExistsError:
            kept.append(path)
    lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else None
    if ignore.is_symlink():
        notify(Finding(ignore, "is a symbolic link and was left as it is", f"make sure that Git ignores {DS_TOOLS}/",
                       level="warning"))
    elif lines is None:
        write(ignore, f"# The Terrazzo installation of `ds.py install`.\n{DS_TOOLS}/\n")
        written.append(ignore)
    elif not {f"{DS_TOOLS}/", DS_TOOLS, f"/{DS_TOOLS}/", f"/{DS_TOOLS}"} & set(lines):
        with ignore.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(("\n" if lines and lines[-1] else "") + f"{DS_TOOLS}/\n")
        written.append(ignore)
    if init_agents(repository, ds_dir if embedded else None, name):
        written.append(repository / "AGENTS.md")
    for path in kept:
        notify(Finding(path, "exists and was kept", level="note"))
    return written, kept


# --- command line --------------------------------------------------------------------------------

COMMANDS = ("init", "install", "check", "build")


def findings_json(command, target, findings):
    try:
        version = base_version()
    except (OSError, ValueError, KeyError):
        version = "0.0.0"  # the base's own files are unreadable
    return oc_tools.findings_json("ds.py", version, command, target, findings)


def parser_for():
    Parser = oc_tools.ArgumentParser  # raises Usage, reported as a finding in the text form or with --json
    parser = Parser(prog="ds.py", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    shared = Parser(add_help=False)
    shared.add_argument("--json", action="store_true", help="print the findings as one JSON "
                        "object to stdout (exit 0: no errors, 1: errors, 2: usage or tool error)")
    folder = {"type": Path, "metavar": "ds-dir", "help": "the folder of design-system.json: the "
              "repository of a separate design system, design/ of a product for an embedded one"}

    def command(name, summary, description):
        sub = commands.add_parser(name, parents=[shared], help=summary, description=description)
        sub.add_argument("ds_dir", **folder)
        return sub

    first = command("init", "write a minimal design system", "Write a minimal design system on "
                    "the vendored brand release that check and build pass at once; never replaces "
                    "a file.")
    first.add_argument("--licence", required=True, help="SPDX identifier or LicenseRef-…")
    first.add_argument("--release", help="release name <owner>/<repository>; default: the brand's "
                       "owner with design-system (separate) or the product's folder (embedded)")
    first.add_argument("--name", help="display name; default: <brand name> design system")
    first.add_argument("--brand", help="the vendored brand release; default: external/brand/ "
                       "(separate) or ../dist/brand/ (embedded)")
    first.add_argument("--copyright", required=True, help="SPDX-FileCopyrightText of the "
                       "release, such as \"2026 Example Co\"")
    first.add_argument("--dark", action="store_true", help="add a dark colour scheme from the "
                       "brand's dark context; default: light only")
    first.add_argument("--embedded", action="store_true", help="embed the design system in design/ "
                       "of the one product that uses it")
    first.add_argument("--force", action="store_true", help="add only the missing files to a "
                       "folder that is not empty")
    command("install", "install the pinned Terrazzo into <ds-dir>/.ds-tools/", "Copy the base's "
            "package.json and package-lock.json into <ds-dir>/.ds-tools/ and run npm ci there; "
            "the only command that needs network.")
    command("check", "check the design system", "Validate design-system.json, VERSION and "
            "CHANGELOG.md, resolve every permutation with Terrazzo and check names, modes, "
            "colours, contrast, scales and extensions.md.")
    build = command("build", "check and build the release", "Run every check and write the "
                    "release (outputs, licences, manifest.json, SHA256SUMS).")
    build.add_argument("--out", type=Path, help="the folder of the release; default: dist/ of a "
                       "separate design system, "
                       "dist/design-system/ of the product of an embedded one")
    build.add_argument("--check", action="store_true", help="compare a fresh build with --out")
    build.add_argument("--since", type=Path, action="append", metavar="PREVIOUS", help="a "
                       "previous release of the design system: report what this build changes "
                       "that breaks products without a major version, and tokens it removes "
                       "without an earlier $deprecated; or a "
                       "name map (a .json file {old name: new token}) for a first migration, "
                       "whose names count as renamed and must be named in the section Migration "
                       "of CHANGELOG.md; may be given twice, once for each")
    return parser


def run_command(args, ds_dir):
    """Runs one command; returns its text output, raises Failure or Usage."""
    if args.ds_dir.name == EMBEDDED_DIR and args.ds_dir.is_symlink():  # in a prepared product it leads out
        raise Failure([Finding(str(args.ds_dir), f"is a symbolic link to {ds_dir}", "pass the folder of the design "
                               "system itself")])
    if args.command == "init":
        written, kept = init(ds_dir, args.embedded, args.release, args.name, args.brand,
                             args.licence, args.copyright, args.force, args.dark)
        if _COLLECTED is not None:  # the text output lists them below
            notify(Finding(ds_dir, f"wrote {len(written)} file(s): "
                           + ", ".join(posix_relpath(p, ds_dir) for p in written), level="note"))
        lines = [f"init: {ds_dir}: wrote {len(written)} file(s)"
                 + (f", kept {len(kept)}" if kept else "")]
        lines += [f"  {posix_relpath(p, ds_dir)}" for p in written]
        lines.append(f"next: ds.py install {ds_dir}, then ds.py check {ds_dir} and ds.py build "
                     f"{ds_dir}")
        return "\n".join(lines)
    if args.command == "install":
        return f"install: {install(ds_dir)}: Terrazzo {pinned()['@terrazzo/cli']}"
    with tempfile.TemporaryDirectory(prefix="ds-") as tmp:
        workdir = Path(tmp)
        if args.command == "check":
            config, _, resolved, contrasts, _, _ = analyse(ds_dir, workdir)
            return (f"check: {config['release']}: {len(resolved['permutations'])} permutation(s), "
                    f"{len(contrasts['pairs'])} contrast pair(s): ok")
        config = load_config(ds_dir)
        # --out is relative to the caller's folder; ds.py never changes it.
        out = out_folder(ds_dir, config, args.out)
        if not args.check:
            problem = out_problem(ds_dir, config, out)
            if problem:
                raise Failure([problem])
        fresh = workdir / "dist"
        build_dist(ds_dir, fresh, workdir)
        if args.since:
            previous, names = since_sources([p.resolve() for p in args.since])
            problems = since_problems(previous, names, fresh, ds_dir)
            if problems:
                raise Failure(problems)
        if args.check:
            problems = differences(fresh, out)
            if problems:
                raise Failure(problems + [Finding(out, "run the build again", level="note")])
            return f"build --check: {out}: up to date"
        try:
            oc_tools.replace_folder(fresh, out)  # out_problem allowed only an empty folder or a release
        except OSError as error:
            raise Failure([Finding(out, f"cannot replace it: {error}", f"check the permissions "
                                   f"of {out}, or pass --out to another folder")])
        return f"build: {out}: {len(read_json(out / oc_release.MANIFEST)['files'])} file(s)"


def main(argv=None):
    """The command line; returns 0 (no errors), 1 (errors found) or 2 (usage error, or the tool
    could not run). With --json, stdout holds exactly one JSON object with the findings."""
    global _COLLECTED, _TARGET
    argv = [str(a) for a in (sys.argv[1:] if argv is None else argv)]
    try:
        args = parser_for().parse_args(argv)
    except Usage as error:
        command = next((a for a in argv if a in COMMANDS), "")
        usage = Finding(error.where or "ds.py", str(error), f"run `{error.where or 'ds.py'} --help`")
        if "--json" in argv:
            print(findings_json(command, "", [usage]), end="")
        else:
            print(usage.as_text(), file=sys.stderr)
        return 2
    ds_dir = args.ds_dir.resolve()
    _COLLECTED = [] if args.json else None
    if Draft202012Validator is None:
        _COLLECTED = None
        missing = Finding("jsonschema", "jsonschema 4.18 or later (with referencing) is not "
                          "installed", "enter the dev shell, or install it into a virtual "
                          "environment: `pip install 'jsonschema>=4.18'`")
        print(findings_json(args.command, args.ds_dir, [missing]) if args.json else missing.as_text(),
              end="" if args.json else "\n", file=sys.stdout if args.json else sys.stderr)
        return 2
    _TARGET = ds_dir
    try:
        try:
            output, code, failures = run_command(args, ds_dir), 0, []
        except Usage as error:
            output, code = None, 2
            where = error.where or f"ds.py {args.command}"
            failures = [Finding(where, str(error), f"run `{where} --help`")]
        except Failure as failure:
            output, code, failures = None, failure.code, failure.problems
        except OSError as error:  # an unreadable file: the tool could not run
            output, code = None, 2
            failures = [Finding(error.filename or ds_dir, error.strerror or str(error),
                                "check that the file exists and can be read")]
        collected = _COLLECTED or []
    finally:
        _COLLECTED, _TARGET = None, None
    if args.json:
        print(findings_json(args.command, args.ds_dir, collected + failures), end="")
        return code
    if output is not None:
        print(output)
        return 0
    oc_tools.print_findings(failures)
    errors = sum(1 for f in failures if f.level == "error")
    print(f"{args.command}: {errors} problem(s)", file=sys.stderr)
    return code


if __name__ == "__main__":
    os.umask(0o022)
    oc_tools.utf8_output()  # UTF-8 on every platform, also on Windows consoles
    sys.exit(main())
