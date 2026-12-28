"""Tests of tools/ds.py against the fictional Example Co design system in tests/fixtures/."""

import argparse
import contextlib
import importlib.machinery
import importlib.util
import io
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from random import Random
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "example-co"
# The tests take Terrazzo from node_modules/ of this repository and test the other places on
# purpose; the Terrazzo that the dev shell names (DS_NODE_MODULES) would come first everywhere.
NODE_MODULES = os.environ.pop("DS_NODE_MODULES", None)
sys.path.insert(0, str(ROOT / "tools"))
import ds  # noqa: E402

VOCABULARY = json.loads((ROOT / "vocabulary" / "v1.json").read_text())


def run(*args):
    """Runs ds.main in-process; returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ds.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def edit(path, change):
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n")


def srgb(hex_value, alpha=1):
    """A DTCG sRGB colour from #rrggbb."""
    rgb = [int(hex_value[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return {"colorSpace": "srgb", "components": rgb, "alpha": alpha, "hex": hex_value}


def colours(**tokens):
    """One permutation of colour tokens, ids with dots written as __ in the keyword names."""
    return {"input": {}, "tokens": {
        k.replace("__", "."): {"$type": "color", "$value": v} for k, v in tokens.items()
    }}


def rerelease(brand, change):
    """Changes the manifest of a vendored brand release and writes it again, so it verifies."""
    manifest = json.loads((brand / "manifest.json").read_text())
    change(manifest)
    extra = {k: v for k, v in manifest.items()
             if k not in ("name", "version", "standard", "executable", "files")}
    ds.oc_release.write_manifest(brand, manifest["name"], manifest["version"],
                                 standard=manifest["standard"], extra=extra)
    ds.oc_release.write_sha256sums(brand)


def reuse_lint(root):
    """The output of `reuse lint` for a folder if it is not compliant, "" if it is; the gate's
    dev shell has `reuse`, outside it the check is skipped."""
    if not shutil.which("reuse"):
        raise unittest.SkipTest("reuse is not installed (enter the dev shell)")
    lint = subprocess.run(["reuse", "--root", str(root), "lint"], capture_output=True, text=True)
    return "" if lint.returncode == 0 else lint.stdout + lint.stderr


def css_rules(css):
    """The rules of tokens.css as (media or None, selector, declarations); nesting deeper than
    one @media around one rule is an error."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

    def blocks(text):
        found, depth, start, prelude = [], 0, 0, ""
        for i, char in enumerate(text):
            if char == "{":
                if depth == 0:
                    prelude, start = text[start:i].strip(), i + 1
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    found.append((prelude, text[start:i]))
                    start = i + 1
        assert depth == 0 and not text[start:].strip(), "unbalanced braces"
        return found

    rules = []
    for prelude, body in blocks(css):
        media = None
        if prelude.startswith("@media "):
            inner = blocks(body)
            assert len(inner) == 1, f"one rule per @media: {prelude}"
            media, (prelude, body) = prelude.removeprefix("@media "), inner[0]
        assert "{" not in body, f"nested block in {prelude}"
        declarations = dict(
            (d.split(":", 1)[0].strip(), d.split(":", 1)[1].strip())
            for d in body.split(";") if d.strip()
        )
        rules.append((media, prelude, declarations))
    return rules


def split_outside(text, separator):
    """text split at a separator that stands in no brackets."""
    parts, depth = [""], 0
    for char in text:
        depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(char, 0)
        if char == separator and depth == 0:
            parts.append("")
        else:
            parts[-1] += char
    return [part.strip() for part in parts if part.strip()]


def parse_selector(text):
    """A complex selector of tokens.css as compounds from the ancestor to the element, each a list of
    tests: ("root",), ("attribute", name, value or None) and ("is" or "not", [selectors])."""
    compounds = []
    for part in split_outside(text, " "):
        tests, rest = [], part.removeprefix("*")
        while rest:
            if rest.startswith(":root"):
                tests.append(("root",))
                rest = rest.removeprefix(":root")
            elif match := re.match(r'\[([a-z-]+)(?:="([^"]*)")?\]', rest):
                tests.append(("attribute", match[1], match[2]))
                rest = rest[match.end():]
            else:
                match = re.match(r":(is|not)\(", rest)
                assert match, f"unknown selector {rest!r}"
                end = next(i for i in range(match.end(), len(rest) + 1) if rest[:i].count("(") == rest[:i].count(")"))
                inner = split_outside(rest[match.end():end - 1], ",")
                tests.append((match[1], [parse_selector(s) for s in inner]))
                rest = rest[end:]
        compounds.append(tests)
    return compounds


def matches(selector, chain):
    """Whether the last element of a chain of nested elements, each its attributes, matches."""
    def test(found):
        kind = found[0]
        if kind == "root":
            return len(chain) == 1
        if kind == "attribute":
            return found[1] in chain[-1] and found[2] in (None, chain[-1][found[1]])
        return any(matches(s, chain) for s in found[1]) == (kind == "is")

    *ancestors, own = selector
    return all(map(test, own)) and (not ancestors or any(
        matches(ancestors, chain[:n]) for n in range(1, len(chain))))


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dist = Path(cls.tmp.name) / "dist"
        code, _, err = run("build", FIXTURE, "--out", cls.dist)
        assert code == 0, err

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy(self):
        target = Path(self.tmp.name) / f"ds-{self.id().rsplit('.', 1)[-1]}"
        shutil.copytree(FIXTURE, target)
        return target

    def copy_of(self, source):
        self.copies = getattr(self, "copies", 0) + 1
        target = source.parent / f"{source.name}-{self.copies}"
        shutil.copytree(source, target, symlinks=True)
        return target

    def read(self, name):
        return (self.dist / name).read_text()

    # check

    def test_fixture_passes_the_check(self):
        code, out, err = run("check", FIXTURE)
        self.assertEqual(code, 0, err)
        self.assertIn("4 permutation(s), 17 contrast pair(s): ok", out)

    def test_name_lint_reports_excluded_names_and_unknown_roles(self):
        ds_dir = self.copy()
        semantic = ds_dir / "src" / "semantic.json"
        colour = {"$type": "color", "$value": "{color.gray.50}", "$description": "A colour"}
        edit(semantic, lambda d: d.update(
            error={"default": colour}, surface={"floating": colour}, action={"x-glow": colour},
        ))
        with (ds_dir / ds.EXTENSIONS).open("a") as extensions:
            extensions.write("- `x-glow`: a glow on actions\n")
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("error.default: uses the excluded name 'error'", err)
        self.assertIn("surface.floating: 'floating' is not a role of 'surface'", err)
        self.assertNotIn("action.x-glow", err)

    def test_a_contrast_miss_only_in_dark_high_is_found(self):
        ds_dir = self.copy()
        high = ds_dir / "src" / "modes" / "high.json"
        edit(high, lambda d: d["border"].update(input={"$value": "{color.gray.700}"}))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        misses = [line for line in err.splitlines() if line.startswith("error:") and " on " in line]
        self.assertEqual(len(misses), 1, err)
        self.assertIn("border.input on surface.default [colorScheme=dark, contrast=high]", misses[0])
        self.assertIn("below 3.0 : 1 (non-text)", misses[0])
        code, _, err = run("build", ds_dir, "--out", ds_dir / "dist")
        self.assertEqual(code, 1, "a contrast miss must fail the build")
        self.assertFalse((ds_dir / "dist").exists())

    def test_contrast_composites_alpha_over_the_surface(self):
        report = json.loads(self.read("json/contrast.json"))
        muted = next(p for p in report["pairs"] if p["foreground"] == "content.muted")
        light = muted["permutations"][0]
        self.assertEqual(light["input"], {"colorScheme": "light", "contrast": "standard"})
        expected = ds.ratio(ds.over(([0.0784, 0.1294, 0.2392], 0.72), ([1, 1, 1], 1))[0], [1, 1, 1])
        self.assertAlmostEqual(light["ratio"], expected, delta=0.01)
        self.assertLess(light["ratio"], 7)  # far below the opaque ink's 15.97

    def test_names(self):
        good = ["action.default.hover", "danger.text", "content.on-action", "x-loyalty.default",
                "content.x-note", "space.4", "data.categorical.1", "action.subtle.text.pressed",
                "action.subtle.x-glow", "surface.default.hover", "border.input.hover",
                "border.width", "font.weight.bold", "font.size.body", "font.line-height.body",
                "breakpoint.compact", "opacity.disabled",
                # own variants and states after every role, as the grammar places them
                "action.default.x-dragged", "surface.raised.x-dragged", "surface.overlay.x-glass",
                "surface.overlay.x-glass.hover", "border.input.x-invalid", "danger.text.x-dragged",
                "font.size.x-huge", "data.categorical.x-extra", "font.weight.x-black",
                "surface.x-glass.hover", "surface.x-glass.x-frosted.hover",
                # a role that shares its name with a state (spec/products.md)
                "border.focus.x-on-action", "border.focus.x-on-action.hover", "content.disabled.x-note"]
        bad = ["action.hover.default", "primary.default", "content.on-primary", "surface.floating",
               "colour.default", "action", "action.bogus.x-glow", "surface.hover",
               "border.input.bogus", "font.weight.heavy", "breakpoint.tiny",
               "surface.floating.x-glass", "surface.raised.x-glass.bogus",
               "surface.default.hover.x-glass", "action.subtle.x-glow.bogus", "action.hover.x-glow",
               "surface.x-glass.hover.default", "surface.x-glass.foo.bar", "radius.x-a b;c:d",
               "radius.X-pill"]
        for name in good:
            self.assertEqual(ds.name_problems(name, VOCABULARY), [], name)
        for name in bad:
            self.assertTrue(ds.name_problems(name, VOCABULARY), name)
        self.assertNotIn("breakpoints", VOCABULARY, "breakpoints are the group breakpoint")

    def test_modifiers(self):
        modifiers = {
            "colorScheme": {"contexts": ["light", "sepia"], "default": "light"},
            "theme": {"contexts": ["a"], "default": "a"},
            "x-tenant": {"contexts": ["north", "south"], "default": None},
        }
        problems = "\n".join(ds.modifier_problems(modifiers, ["semantic"], VOCABULARY))
        self.assertIn("colorScheme context 'sepia'", problems)
        self.assertIn("modifier 'theme' is neither reserved nor own", problems)
        self.assertIn("modifier 'x-tenant' needs a default context", problems)
        self.assertIn("no set named 'semantic'", "\n".join(ds.modifier_problems({}, [], VOCABULARY)))

    def test_spacing_must_ascend(self):
        dim = lambda v: {"$type": "dimension", "$value": {"value": v, "unit": "px"}}
        tokens = {"space.1": dim(4), "space.2": dim(4), "space.3": dim(12)}
        problems = ds.scale_problems({"permutations": [{"input": {}, "tokens": tokens}]})
        self.assertEqual(len(problems), 1)
        self.assertIn("space.1 → space.2", problems[0])

    def test_contrast_levels_and_kinds(self):
        grey = srgb("#767676")  # 4.54 : 1 on white
        resolved = {"permutations": [colours(fg=grey, surface__default=srgb("#ffffff"))]}
        pair = lambda kind: {"foreground": "fg", "background": "surface.default", "kind": kind}
        config = {"contrast": {"level": "AAA", "pairs": [pair("text"), pair("large-text"),
                                                         pair("non-text")]}}
        report, problems = ds.contrast(resolved, config)
        self.assertEqual([p["minimum"] for p in report["pairs"]], [7.0, 4.5, 3.0])
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("4.54 : 1 is below 7.0 : 1 (text)", problems[0])
        config["contrast"]["level"] = "AA"
        report, problems = ds.contrast(resolved, config)
        self.assertEqual([p["minimum"] for p in report["pairs"]], [4.5, 3.0, 3.0])
        self.assertEqual(problems, [])

    def test_a_translucent_background_is_composited_over_its_over_token(self):
        tokens = colours(fg=srgb("#ffffff"), panel=srgb("#000000", 0.5),
                         surface__default=srgb("#ffffff"), surface__inverse=srgb("#000000"),
                         veil=srgb("#000000", 0.2))
        pairs = [{"foreground": "fg", "background": "panel"},
                 {"foreground": "fg", "background": "panel", "over": "surface.inverse"},
                 {"foreground": "fg", "background": "panel", "over": "veil"}]
        report, problems = ds.contrast({"permutations": [tokens]},
                                       {"contrast": {"pairs": pairs}})
        grey = ds.ratio([1, 1, 1], [0.5, 0.5, 0.5])  # white over black at 50 % on white
        self.assertAlmostEqual(report["pairs"][0]["permutations"][0]["ratio"], grey, delta=0.01)
        self.assertEqual(report["pairs"][1]["permutations"][0]["ratio"], 21.0)
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("fg on panel [default]: 3.97 : 1 is below 4.5", problems[0])
        self.assertIn("veil under a translucent background must be opaque", problems[1])

    def test_colours_need_an_srgb_value(self):
        oklch = {"colorSpace": "oklch", "components": [0.7, 0.1, 180]}
        self.assertEqual(ds.rgba({**oklch, "hex": "#4bb3a1"})[0], [0x4b / 255, 0xb3 / 255, 0xa1 / 255])
        with self.assertRaisesRegex(ValueError, "hex #33aa77 does not match the components"):
            ds.rgba({**oklch, "hex": "#33aa77"})
        shadow = {"$type": "shadow", "$value": {"color": oklch}}
        problems = ds.colour_problems({"permutations": [{"input": {}, "tokens": {
            "shadow.raised": shadow, "x-glow.default": {"$type": "color", "$value": oklch},
        }}]})
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("shadow.raised [default]: colour space 'oklch' without", problems[0])
        ds_dir = self.copy()
        edit(ds_dir / "src" / "modes" / "dark.json", lambda d: d.update(
            {"x-glow": {"$type": "color", "default": {"$value": oklch}}}))
        edit(ds_dir / "src" / "modes" / "light.json", lambda d: d.update(
            {"x-glow": {"$type": "color", "default": {"$value": {**oklch, "hex": "#4bb3a1"}}}}))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1, "an oklch colour without hex outside contrast pairs fails")
        self.assertIn("error: x-glow.default [colorScheme=dark, contrast=standard]: colour space", err)
        self.assertNotIn("colorScheme=light", err)

    def brand_modifier(self, ds_dir, source):
        """Adds a modifier `brand` whose context example-night reads source."""
        def add_modifier(resolver):
            default = resolver["sets"].pop("brand")["sources"]
            resolver["modifiers"]["brand"] = {
                "contexts": {"example": default, "example-night": [{"$ref": source}]},
                "default": "example",
            }
            resolver["resolutionOrder"][0] = {"$ref": "#/modifiers/brand"}

        edit(ds_dir / "src" / "example.resolver.json", add_modifier)

    def test_a_brand_modifier_switches_to_a_brand_with_another_palette(self):
        ds_dir = self.copy()
        night = ds_dir / "external" / "brand-night"
        shutil.copytree(ds_dir / "external" / "brand", night)
        coral = srgb("#f97362")

        def palette(tokens):  # another teal and a colour the first brand does not have
            tokens["color"]["palette"]["teal"]["$value"].update(
                components=[0.0667, 0.3686, 0.349], hex="#115e59")
            tokens["color"]["palette"]["coral"] = {"$value": coral}
            tokens["color"]["role"]["x-night-accent"] = {"$value": "{color.palette.coral}"}

        edit(night / "tokens" / "tokens.json", palette)
        rerelease(night, lambda m: m.update(brand={**m["brand"], "slug": "example-night"}))
        self.brand_modifier(ds_dir, "../external/brand-night/tokens/tokens.json")
        code, out, err = run("check", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn("8 permutation(s)", out)
        with tempfile.TemporaryDirectory() as tmp:
            config = ds.load_config(ds_dir)
            resolved = ds.resolve(ds_dir, config, ds.node_modules(ds_dir), Path(tmp))
        for permutation in resolved["permutations"]:
            self.assertFalse([i for i in permutation["tokens"] if i.startswith("color.")])
        night_light = next(p for p in resolved["permutations"]
                           if p["input"] == {"colorScheme": "light", "contrast": "standard",
                                             "brand": "example-night"})
        self.assertEqual(night_light["tokens"]["action.default"]["$value"]["hex"], "#115e59")
        code, _, err = run("build", ds_dir, "--out", ds_dir / "dist")
        self.assertEqual(code, 0, err)
        self.assertNotIn("--ds-color-", (ds_dir / "dist" / "css" / "tokens.css").read_text())
        # A colour primitive in the set semantic stays primitive too.
        edit(ds_dir / "src" / "semantic.json", lambda d: d.update(
            color={"$type": "color", "x-extra": {"$value": coral}}))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 0, err)

    def test_a_brand_modifier_needs_every_brand_as_a_context(self):
        ds_dir = self.copy()
        self.brand_modifier(ds_dir, "../external/brand/tokens/tokens.json")
        cases = {
            "a set 'brand' would fill missing names": lambda r: r["sets"].update(
                brand={"sources": [{"$ref": "../external/brand/tokens/tokens.json"}]}),
            "modifier has a source that is no file": lambda r: r["modifiers"]["brand"]["contexts"].update(
                {"x-rogue": [{"color": {"palette": {"teal": {"$type": "color", "$value": srgb("#b91c1c")}}}}]}),
            "'#/sets/primitive' is no plain relative path": lambda r: r["modifiers"]["brand"]["contexts"].update(
                {"x-rogue": [{"$ref": "#/sets/primitive"}]}),
            "the default context of modifier 'brand' must read": lambda r: r["modifiers"]["brand"][
                "contexts"].update(example=[]),
        }
        for expected, change in cases.items():
            with self.subTest(expected):
                case = self.copy_of(ds_dir)
                edit(case / "src" / "example.resolver.json", change)
                code, _, err = run("check", case)
                self.assertEqual(code, 1, err)
                self.assertIn(expected, err)

    def test_brand_names_come_only_from_brand_releases(self):
        ds_dir = self.copy()
        rogue = {"color": {"palette": {"teal": {"$type": "color", "$value": srgb("#b91c1c")}}}}
        cases = {
            "resolutionOrder must only refer to named sets and modifiers": lambda d: edit(
                d / "src" / "example.resolver.json", lambda r: r["resolutionOrder"].insert(
                    1, {"type": "set", "name": "x-rogue", "sources": [rogue]})),
            "set 'semantic' declares color.palette": lambda d: edit(
                d / "src" / "semantic.json", lambda s: s.update(rogue)),
            "modifiers must be an object of modifiers": lambda d: edit(
                d / "src" / "example.resolver.json", lambda r: r["modifiers"]["contrast"].update(
                    default=["standard"])),
            "sets must be an object of sets": lambda d: edit(
                d / "src" / "example.resolver.json", lambda r: r.update(sets=[])),
        }
        for expected, change in cases.items():
            with self.subTest(expected):
                case = self.copy_of(ds_dir)
                change(case)
                code, _, err = run("check", case)
                self.assertEqual(code, 1, err)
                self.assertIn(expected, err)
                code, _, err = run("build", case, "--out", case / "dist")
                self.assertEqual(code, 1, err)
                self.assertNotIn("Traceback", err)

    def test_sources_are_plain_relative_json_files(self):
        ds_dir = self.copy()
        (ds_dir / "src" / "evil.json").write_text('{"x-evil": {"$type": "number", "$value": 1}}\n')
        (ds_dir / "src" / "comment.json").write_text('{ // a comment\n}\n')
        (ds_dir / "src" / "latin1.json").write_bytes(b'{"x": "\xe9"}\n')
        (ds_dir / "src" / "link").symlink_to("../external/brand/fonts")
        cases = {
            "evil.json#/inner": "no plain relative path", "ev%69l.json": "no plain relative path",
            "evil.json?x": "no plain relative path", "file:///etc/evil.json": "no plain relative path",
            "http://127.0.0.1:9/evil.json": "no plain relative path", "evil\u0000.json": "no plain relative path",
            "link/../evil.json": "passes a symbolic link", "comment.json": "no plain JSON file",
            "latin1.json": "no plain JSON file",
        }
        for ref, expected in cases.items():
            with self.subTest(ref):
                case = self.copy_of(ds_dir)
                edit(case / "src" / "example.resolver.json",
                     lambda r: r["sets"]["semantic"]["sources"].append({"$ref": ref}))
                code, _, err = run("check", case)
                self.assertEqual(code, 1, err)
                self.assertIn(expected, err)
                self.assertNotIn("Traceback", err)

    def test_output_names_must_not_collide(self):
        ds_dir = self.copy()
        edit(ds_dir / "src" / "semantic.json", lambda d: d["radius"].update({
            "x-pill-hover": {"$value": {"value": 2, "unit": "px"}},
            "x-pill": {"hover": {"$value": {"value": 1, "unit": "px"}}},
        }))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("both become the CSS name radius-x-pill-hover", err)
        edit(ds_dir / "src" / "semantic.json", lambda d: (d["radius"].pop("x-pill-hover"), d["radius"].pop(
            "x-pill"), d["radius"].update({"x-a1": {"$value": {"value": 1, "unit": "px"}},
                                           "x-a": {"1": {"$value": {"value": 2, "unit": "px"}}}})))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("both become the flat name radiusXA1", err)

    def test_a_brand_modifier_reads_only_verified_brand_releases(self):
        ds_dir = self.copy()
        loose = ds_dir / "src" / "brands" / "night.json"
        loose.parent.mkdir()
        shutil.copyfile(ds_dir / "external" / "brand" / "tokens" / "tokens.json", loose)
        self.brand_modifier(ds_dir, "brands/night.json")
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("modifier 'brand' reads", err)
        self.assertIn("lies in no vendored brand release", err)
        night = ds_dir / "external" / "brand-night"
        shutil.copytree(ds_dir / "external" / "brand", night)
        edit(ds_dir / "src" / "example.resolver.json", lambda r: r["modifiers"]["brand"].update(
            contexts={"example": [{"$ref": "../external/brand/tokens/tokens.json"}], "example-night": [
                {"$ref": "../external/brand-night/tokens/tokens.json"}]}))
        rerelease(night, lambda m: m["standard"].update(version="99.0.0"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("error: external/brand-night/: manifest.json: built with brand-base 99.0.0, a "
                      "newer major version", err)
        self.assertNotIn("error: external/brand/:", err, "the main brand release passes")
        rerelease(night, lambda m: (m["standard"].update(version="0.1.0"), m["usage"].clear()))
        code, _, err = run("check", ds_dir)
        self.assertIn("error: external/brand-night/: manifest.json: usage: 'onLight' is a required "
                      "property\n  hint: fix this in the brand's repository", err)
        edit(night / "tokens" / "tokens.json", lambda d: d["color"]["palette"].pop("night"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("error: external/brand-night/: tokens/tokens.json: content differs from the "
                      "manifest", err)

    def test_the_brand_release_must_have_the_fields_the_pipeline_uses(self):
        ds_dir = self.copy()
        brand = ds_dir / "external" / "brand"
        rerelease(brand, lambda m: (m.pop("brand"), m.pop("fonts")))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("manifest.json: (root): 'brand' is a required property", err)
        rerelease(brand, lambda m: m.update(brand={"slug": "example", "name": "Example Co",
                                                   "cssPrefix": "ex"}))
        code, _, err = run("check", ds_dir)
        self.assertIn("ships fonts/woff2/example-sans-bold.woff2 but manifest.json has no fonts", err)
        (brand / "fonts" / "fonts.css").write_text("/* changed */\n")
        code, _, err = run("check", ds_dir)
        self.assertIn("fonts/fonts.css: content differs from the manifest", err)

    def test_the_brand_release_follows_the_manifest_schema_of_brand_base(self):
        manifest = json.loads((FIXTURE / "external" / "brand" / "manifest.json").read_text())
        # Offline: the schema of brand-base and that of common it references come from this base.
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            self.assertEqual(ds.brand_manifest_problems(manifest), [])
            problems = ds.brand_manifest_problems({**manifest, "usage": {}, "brand": {
                "slug": "Example", "name": "Example Co", "cssPrefix": "ex"}})
        self.assertEqual(
            [p.message for p in problems],
            ["brand/slug: 'Example' does not match '^[a-z0-9]+(-[a-z0-9]+)*$'",
             "usage: 'onLight' is a required property"])
        self.assertIn("manifest schema of brand-base (schemas/", problems[0].hint)
        # The fields common requires come through the schema of brand-base.
        self.assertIn("(root): 'version' is a required property", [
            p.message for p in ds.brand_manifest_problems(
                {k: v for k, v in manifest.items() if k != "version"})])
        ds_dir = self.copy()
        rerelease(ds_dir / "external" / "brand", lambda m: m["assets"].clear())
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("error: external/brand/: manifest.json: assets: {} should be non-empty", err)
        self.assertIn("hint: fix this in the brand's repository and vendor its new release: its "
                      "manifest.json must follow the manifest schema of brand-base", err)

    def test_a_missing_jsonschema_or_referencing_stops_the_tool(self):
        with mock.patch.object(ds, "Draft202012Validator", None):
            code, _, err = run("check", FIXTURE)
        self.assertEqual(code, 2)
        self.assertIn("error: jsonschema: jsonschema 4.18 or later (with referencing) is not "
                      "installed\n  hint: enter the dev shell", err)

    def test_a_brand_of_a_newer_brand_base_is_no_error(self):
        vendored = json.loads((ROOT / "external" / "brand-base" / "manifest.json").read_text())
        self.assertEqual(vendored["name"], ds.BRAND_BASE)
        self.assertEqual(ds.oc_tools.version_tuple(vendored["version"])[:2], ds.BRAND_BASE_KNOWN,
                         "the version whose schema this base ships")
        known = ".".join(map(str, ds.BRAND_BASE_KNOWN))
        self.assertIn(f"whose schema it ships ({known})", " ".join(
            (ROOT / "spec" / "checks.md").read_text().split()))
        ds_dir = self.copy()
        brand = ds_dir / "external" / "brand"

        def unknown(manifest):  # fields of a later brand-base, wherever it adds them
            manifest["newField"] = {"a": 1}
            for part in ("brand", "usage", "standard"):
                manifest[part]["newOptional"] = "x"
            next(iter(manifest["assets"].values()))["newOptional"] = "x"
            manifest.setdefault("roles", {"light": ["text"]})["print"] = ["text", "accent"]
        rerelease(brand, unknown)
        for version, level in ((f"{known}.9", None), ("0.99.0", "warning"), ("99.0.0", "error")):
            with self.subTest(version):
                rerelease(brand, lambda m: m["standard"].update(version=version))
                code, out, _ = run("check", ds_dir, "--json")
                found = [f for f in json.loads(out)["findings"] if "built with brand-base" in f["message"]]
                self.assertEqual([f["level"] for f in found], [level] if level else [], out)
                self.assertEqual(code, 1 if level == "error" else 0, out)
        rerelease(brand, lambda m: m["standard"].update(version="0.99.0"))
        fresh = Path(self.tmp.name) / "init-newer"
        shutil.copytree(brand, fresh / "external" / "brand")
        code, _, err = run("init", fresh, "--licence", "MIT", "--copyright", "2026 Example Co")
        self.assertEqual(code, 0, err)
        self.assertIn("warning: external/brand/manifest.json: built with brand-base 0.99.0", err)
        # A version that is no semantic version is the schema's error, not a version of brand-base.
        rerelease(brand, lambda m: m["standard"].update(version="7"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("error: external/brand/: manifest.json: standard/version: '7' does not match", err)
        self.assertNotIn("built with brand-base 7", err)
        rerelease(brand, lambda m: m["standard"].update(name="openconventions/handbook-base",
                                                        version="0.1.0"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("manifest.json: names the standard 'openconventions/handbook-base', not "
                      "openconventions/brand-base: no brand release", err)
        self.assertIn("hint: vendor the dist/ of a brand built with brand-base", err)
        manifest = json.loads((brand / "manifest.json").read_text())
        self.assertEqual([p.message for p in ds.standard_problems(
            {k: v for k, v in manifest.items() if k != "standard"})],
            ["names no standard, not openconventions/brand-base: no brand release"])
        # init refuses such a brand release as well.
        fresh = Path(self.tmp.name) / "init-unsupported"
        shutil.copytree(brand, fresh / "external" / "brand")
        code, _, err = run("init", fresh, "--licence", "MIT", "--copyright", "2026 Example Co")
        self.assertEqual(code, 1)
        self.assertIn("names the standard 'openconventions/handbook-base'", err)

    def test_the_resolver_brand_set_must_read_the_configured_brand(self):
        ds_dir = self.copy()
        shutil.copytree(ds_dir / "external" / "brand", ds_dir / "external" / "other")
        edit(ds_dir / ds.CONFIG, lambda d: d.update(brand="external/other/"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("set 'brand' reads", err)
        self.assertIn("outside the brand release external/other/", err)

    def test_every_on_role_needs_its_fill_and_a_pair(self):
        colour = {"$type": "color", "$value": srgb("#ffffff")}
        ids = ["content.on-action", "action.default", "content.on-x-glow"]
        resolved = {"permutations": [{"input": {}, "tokens": dict.fromkeys(ids, colour)}]}
        problems = ds.fill_problems(resolved, {"contrast": {"pairs": []}})
        self.assertEqual(problems, [
            "content.on-action: no contrast pair with action.default in design-system.json",
            "content.on-x-glow: no fill x-glow.default for it",
        ])

    def test_a_web_design_system_checks_its_text_and_its_focus_ring(self):
        def findings(*pairs, outputs=("json", "contrast", "css"), more=(), types=()):
            ids = ["surface.default", "content.default", "border.focus", *more]
            tokens = {i: {"$type": dict(types).get(i, "color"), "$value": srgb("#ffffff")} for i in ids}
            pairs = [dict(zip(("foreground", "background", "kind"), p)) for p in pairs]
            found = ds.pair_problems({"permutations": [{"input": {}, "tokens": tokens}]},
                                     {"contrast": {"pairs": pairs}, "outputs": list(outputs)})
            return [(f.level, f.where, f.message.partition(" in design-system")[0]) for f in found]

        text = ("content.default", "surface.default")
        focus = ("border.focus", "surface.default", "non-text")
        lost_text = ("content.default", "no contrast pair of the kind text with surface.default")
        lost_focus = ("border.focus", "no contrast pair of the kind non-text with surface.default")
        self.assertEqual(findings(text, focus), [])
        self.assertEqual(findings(), [("error", *lost_text), ("error", *lost_focus)])
        self.assertEqual(findings((*text, "non-text"), focus), [("error", *lost_text)])
        self.assertEqual(findings(outputs=("json", "contrast", "ts")),
                         [("warning", *lost_text), ("warning", *lost_focus)])
        # Every other colour that is read or seen is a warning until some pair checks it.
        more = ["border.input", "border.default", "content.muted", "content.disabled", "content.inverse",
                "danger.text", "content.x-note", "content.on-action", "action.default", "action.hover", "action.pressed"]
        alone = "in no contrast pair, so nothing checks that it can be read or seen"
        self.assertEqual(findings(text, focus, ("content.on-action", "action.default", "non-text"),
                                  ("content.on-action", "action.pressed"), more=more), [
            ("warning", "border.input", alone), ("warning", "content.inverse", alone),
            ("warning", "content.muted", alone),
            ("warning", "content.on-action", "has only a non-text pair with action.default, so its text may be "
                                             "unreadable"),
            ("warning", "content.on-action", "no contrast pair with action.hover"),
            ("warning", "danger.text", alone)])
        # A pair takes only colours: what is none gives a warning instead of advice nobody can follow.
        unchecked = lambda token, pair: ("warning", pair[0], f"{token} is no token of the $type color, so nothing "
                                         f"checks the contrast of {pair[0]} on {pair[1]}")
        self.assertEqual(findings(text, types={"border.focus": "border"}), [unchecked("border.focus", focus)])
        self.assertEqual(findings(types={"surface.default": "gradient"}),
                         [unchecked("surface.default", text), unchecked("surface.default", focus)])
        self.assertEqual(findings(text, focus, ("content.on-action", "action.default"), types={"action.hover": "gradient"},
                                  more=["content.on-action", "action.default", "action.hover"]),
                         [unchecked("action.hover", ("content.on-action", "action.hover"))])
        # The hint names only a background that exists.
        hints = [f.hint for f in ds.pair_problems({"permutations": [{"input": {}, "tokens": {
            i: {"$type": "color"} for i in ("content.inverse", "content.muted", "surface.default")}}]},
            {"contrast": {"pairs": []}})]
        self.assertEqual(hints, [
            "add a pair of content.inverse and the background it stands on to contrast.pairs in design-system.json",
            'add {"foreground": "content.muted", "background": "surface.default"} to contrast.pairs in '
            "design-system.json"])
        ds_dir = self.copy()
        edit(ds_dir / "src" / "semantic.json", lambda d: d["border"].pop("focus", None))
        for mode in (ds_dir / "src" / "modes").glob("*.json"):
            edit(mode, lambda d: d.get("border", {}).pop("focus", None))
        edit(ds_dir / "src" / "semantic.json", lambda d: d["border"].update(focus={
            "$type": "border", "$description": "Focus ring", "$value": {
                "color": srgb("#1a1a1a"), "width": {"value": 2, "unit": "px"}, "style": "solid"}}))
        edit(ds_dir / ds.CONFIG, lambda c: c["contrast"].update(pairs=[
            p for p in c["contrast"]["pairs"] if p["foreground"] != "border.focus"]))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn("warning: border.focus: border.focus is no token of the $type color", err)
        shutil.rmtree(ds_dir)
        ds_dir = self.copy()
        edit(ds_dir / ds.CONFIG, lambda c: c["contrast"].update(pairs=[
            p for p in c["contrast"]["pairs"] if (p["foreground"], p["background"]) != text]))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("error: content.default: no contrast pair of the kind text with surface.default in "
                      "design-system.json, which every web page needs\n  hint: add "
                      '{"foreground": "content.default", "background": "surface.default"} to contrast.pairs', err)

    def test_a_dimension_is_in_px_or_rem(self):
        ds_dir = self.copy()

        def use_em(tokens):
            tokens["text"]["body"]["$value"].update(
                fontSize={"value": 40, "unit": "px"}, letterSpacing={"value": 0.02, "unit": "em"})
            tokens["radius"]["control"]["$value"] = {"value": 0.5, "unit": "em"}
        edit(ds_dir / "src" / "semantic.json", use_em)
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(code, 1, out)
        errors = {f["where"]: (f["message"], f["hint"]) for f in json.loads(out)["findings"] if f["level"] == "error"}
        self.assertEqual(errors, {
            "text.body": ("letterSpacing: 0.02em is no dimension of DTCG 2025.10, which has px and rem",
                          "write it in px or rem, for the font size of text.body 0.8px"),
            "radius.control": ("0.5em is no dimension of DTCG 2025.10, which has px and rem", "write it in px or rem")})
        edit(ds_dir / "src" / "semantic.json", lambda d: (
            d["text"]["body"]["$value"].update(letterSpacing={"value": 0.8, "unit": "px"}),
            d["radius"]["control"].update({"$value": {"value": 0.25, "unit": "rem"}})))
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        ts = (ds_dir / "dist" / "ts" / "tokens.ts").read_text()
        self.assertIn('"letterSpacing": 0.8', ts)
        self.assertIn('"radiusControl": 4', ts)

    def test_the_type_of_a_token_fits_its_name(self):
        tokens = {"space.2": "number", "radius.control": "color", "radius.x-odd": "color", "space.4": "dimension",
                  "font.weight.bold": "number", "border.width": "dimension", "border.input": "color",
                  "action.default": "gradient", "content.on-x-glow": "gradient", "x-own.thing": "string",
                  "shadow.color": "shadow"}
        resolved = {"permutations": [{"input": {}, "tokens": {i: {"$type": t} for i, t in tokens.items()}}] * 2}
        problems = ds.type_problems(resolved, "x-")
        self.assertEqual(problems, ["space.2: has the $type number, not dimension, as its name says",
                                    "radius.control: has the $type color, not dimension, as its name says",
                                    "shadow.color: has the $type shadow, not color, as its name says"])
        self.assertEqual({p.level for p in problems}, {"warning"})
        # Every group and intent of the vocabulary has a type.
        groups = [*VOCABULARY["groups"], *VOCABULARY["intents"]]
        self.assertEqual([g for g in groups if not any(p.fullmatch(f"{g}.default") for p, _ in ds.TYPES)], [])

    # Terrazzo

    def test_a_broken_or_hanging_terrazzo_is_no_mistake_in_the_tokens(self):
        modules = Path(self.tmp.name) / "broken-modules"
        shutil.copytree(ROOT / "node_modules" / "@terrazzo", modules / "@terrazzo")  # without what it needs
        with mock.patch.dict(os.environ, {ds.NODE_MODULES_ENV: str(modules)}):
            code, _, err = run("check", FIXTURE)
        self.assertEqual(code, 2, err)
        self.assertIn("error: Terrazzo: cannot run: ", err)
        self.assertNotIn("fix the token file", err)
        with mock.patch.object(ds, "TERRAZZO_TIMEOUT", 0.01):
            code, _, err = run("check", FIXTURE)
        self.assertEqual(code, 2, err)
        self.assertIn("error: Terrazzo: did not finish within 0.01 seconds and was stopped", err)

    # outputs

    def test_the_catalogue_shows_the_colours_it_measures(self):
        tokens = {"surface.default": srgb("#0b1120"), "surface.raised": srgb("#ffffff", 0.1),
                  "content.default": srgb("#ffffff")}
        resolved = {"modifiers": {}, "permutations": [{"input": {}, "tokens": {
            i: {"$type": "color", "$value": v} for i, v in tokens.items()}}]}
        report, problems = ds.contrast(resolved, {"contrast": {"pairs": [
            {"foreground": "content.default", "background": "surface.raised"}]}})
        self.assertEqual(problems, [])
        page = ds.build_catalog({"release": "example-co/design-system"}, "1.0.0", resolved, report, None)
        self.assertIn('style="color:#ffffff;background:#232936">Aa</span>', page, "composited, not over the page")
        self.assertIn('<tr><th scope="col">Pair</th><th scope="col">Kind</th><th scope="col">default</th></tr>', page)
        self.assertIn('<tr><th scope="row"><code>content.default</code> on <code>surface.raised</code></th>', page)
        self.assertIn('<tr><th scope="row"><code>text.body</code>', self.read("catalog/index.html"))
        self.assertNotRegex(self.read("catalog/index.html"), "<th>|<tr><td>")

    def test_css_switches_every_modifier_by_attribute_and_system_setting(self):
        css = self.read("css/tokens.css")
        self.assertIn(":where(:root) {", css)
        for needle in ['[data-theme="dark"]', '[data-theme="light"]', '[data-contrast="high"]',
                       "@media (prefers-color-scheme: dark) {", "@media (prefers-contrast: more) {",
                       "@media (prefers-color-scheme: dark) and (prefers-contrast: more) {",
                       "color-scheme: dark;", "--ds-content-default:"]:
            self.assertIn(needle, css)
        self.assertNotIn("var(--ds-color-", css, "primitives must not leak into the output")
        # Rules with more system conditions come later, so the most specific one wins.
        entries, varying = ds.css_entries(json.loads(self.read("json/tokens.json")))
        counts = [len(e["media"]) for e in entries]
        self.assertEqual(counts, sorted(counts))
        self.assertIn("content.muted", varying["colorScheme", "contrast"])
        self.assertFalse(any("space.4" in ids for ids in varying.values()))

    def test_css_groups_hold_only_the_tokens_their_modifiers_change(self):
        value = lambda n: {"$type": "dimension", "$value": {"value": n, "unit": "px"}}
        permutations = [
            {"input": {"colorScheme": c, "contrast": k, "motion": m},
             "tokens": {"surface.default": value(c == "dark"), "border.width": value(c == "dark" and k == "high"),
                        "duration.fast": value(m == "full"), "space.4": value(16)}}
            for c in ("light", "dark") for k in ("standard", "high") for m in ("full", "reduced")]
        modifiers = {"colorScheme": {"contexts": ["light", "dark"], "default": "light"},
                     "contrast": {"contexts": ["standard", "high"], "default": "standard"},
                     "motion": {"contexts": ["full", "reduced"], "default": "full"}}
        resolved = {"modifiers": modifiers, "permutations": permutations}
        self.assertEqual(ds.css_groups(resolved), {
            ("colorScheme", "contrast"): ["border.width"], ("motion",): ["duration.fast"],
            ("colorScheme",): ["surface.default"]})
        entries, _ = ds.css_entries(resolved)
        reduced = [e for e in entries if e["include"] == ["duration.fast"] and e["input"]["motion"] == "reduced"]
        self.assertEqual([(e["selectors"], e["media"], e["label"]) for e in reduced], [
            (['[data-motion="reduced"]'], [], "motion=reduced"),
            ([":root:not([data-motion])"], ["(prefers-reduced-motion: reduce)"], "motion=reduced")])

    def test_css_sets_color_scheme_when_no_token_depends_on_it(self):
        source = self.copy()

        def rules(high):
            ds_dir = self.copy_of(source)
            edit(ds_dir / "src" / "example.resolver.json", lambda d: (
                d["modifiers"]["colorScheme"]["contexts"].update(
                    dark=d["modifiers"]["colorScheme"]["contexts"]["light"]),
                d["modifiers"]["contrast"]["contexts"].update(high=high)))
            code, _, err = run("build", ds_dir)
            self.assertEqual(code, 0, err)
            return css_rules((ds_dir / "dist" / "css" / "tokens.css").read_text())

        dark = [(media, selector) for media, selector, found in rules([{"$ref": "modes/high.json"}])
                if found.get("color-scheme") == "dark"]
        self.assertTrue(any(media is None and '[data-theme="dark"]' in selector for media, selector in dark), dark)
        self.assertTrue(any(media == "(prefers-color-scheme: dark)" and ":root:not([data-theme])" in selector
                            for media, selector in dark), dark)
        self.assertEqual(len(rules([])), 1, "without a token that varies, the default rule is all there is")

    def test_css_comments_describe_the_token_itself_once(self):
        css = self.read("css/tokens.css")
        self.assertIn("  /* Raised surfaces */\n  --ds-shadow-raised:", css)
        self.assertEqual(css.count("/* Shadow colour */"), 1, "not on the shadow that refers to it")
        self.assertEqual(css.count("/* Body text */\n  --ds-text-body"), 1, "not on every part of the style")

    def test_a_description_never_becomes_a_declaration(self):
        texts = {"space.1": "Step one\n---\nDetails", "space.2": "Step\n--ds-space-1: 99px;\n// more",
                 "space.3": "x */ --ds-space-1: 98px; /*\n*/ } body { color: red } /*",
                 "space.4": "First\n--ds-space-9: 1px;"}
        ds_dir = self.copy()

        def describe(tokens):
            for token_id, text in texts.items():
                tokens["space"][token_id.partition(".")[2]]["$description"] = text
            tokens["radius"]["panel"]["$deprecated"] = "x */ --ds-space-1: 97px; /*\n--ds-space-1: 96px;"
        edit(ds_dir / "src" / "semantic.json", describe)
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        css = (ds_dir / "dist" / "css" / "tokens.css").read_text()
        self.assertEqual(css_rules(css), css_rules(self.read("css/tokens.css")), "only comments differ")
        self.assertIn("  /* Step one --- Details */\n  --ds-space-1: 4px;", css)

    def test_a_value_that_breaks_the_css_stops_the_build(self):
        ds_dir = self.copy()
        text = lambda value: lambda d: d.update({"x-note": {"text": {"$type": "string", "$value": value}}})
        edit(ds_dir / "src" / "semantic.json", text("a; --ds-space-1: 99px"))
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("CSS cannot hold this value of a token: --ds-x-note-text: a; --ds-space-1: 99px;", err)
        # A value that Terrazzo leaves out would be a variable that products miss.
        edit(ds_dir / "src" / "semantic.json", text(""))
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("error: x-note.text: has no variable in css/tokens.css\n", err)
        self.assertFalse((ds_dir / "dist").exists())

    def test_a_font_name_that_css_cannot_hold_is_refused(self):
        ds_dir = self.copy()
        names = lambda *value: lambda d: d["font"]["body"].update({"$value": [*value, "serif"]})
        for name in ('"Example Sans"', '"Example" "Sans"', "Example\\", "Example\nSans"):
            edit(ds_dir / "src" / "semantic.json", names(name))
            code, _, err = run("check", ds_dir)
            self.assertEqual(code, 1, name)
            self.assertIn(f"error: font.body: the font name {name!r} holds a double quote, a backslash or", err)
        edit(ds_dir / "src" / "semantic.json", names("Example's Sans"))
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn("--ds-font-body: \"Example's Sans\", serif;", (ds_dir / "dist/css/tokens.css").read_text())
        # Without the css output, any name is fine.
        edit(ds_dir / "src" / "semantic.json", names('Example "Sans"'))
        edit(ds_dir / ds.CONFIG, lambda c: c.update(outputs=["json", "contrast", "ts"]))
        self.assertEqual(run("check", ds_dir)[0], 0)

    def test_nested_elements_get_the_values_of_their_nearest_contexts(self):
        """Evaluates the selectors as a browser does, for random nested elements within the documented
        limit (docs/reference-tool.md): at most two values of one modifier on the way to an element."""
        modifiers = {"colorScheme": {"contexts": ["light", "dark"], "default": "light"},
                     "contrast": {"contexts": ["standard", "high"], "default": "standard"},
                     "motion": {"contexts": ["full", "reduced"], "default": "full"}}
        names = list(modifiers)
        inputs = [dict(zip(names, c)) for c in itertools.product(*(m["contexts"] for m in modifiers.values()))]
        depends = {"both": names[:2], "scheme": names[:1], "motion": names[2:], "all": names, "none": []}
        value = lambda token, input: " ".join(input[n] for n in depends[token])
        permutations = [{"input": i, "tokens": {t: {"$type": "string", "$value": value(t, i)} for t in depends}}
                        for i in inputs]
        entries, _ = ds.css_entries({"modifiers": modifiers, "permutations": permutations})
        for entry in entries:
            entry["parsed"] = [parse_selector(s) for s in entry["selectors"]]
        random = Random(20)
        for _ in range(3000):
            system = {n: random.choice(m["contexts"]) for n, m in modifiers.items()}
            media = {ds.MEDIA[n, c] for n, c in system.items() if c != modifiers[n]["default"]}
            chain = [{} for _ in range(random.randint(1, 6))]
            for name, modifier in modifiers.items():
                for element in random.sample(chain, min(len(chain), random.randint(0, 2))):
                    element[ds.attribute(name)] = random.choice(modifier["contexts"])
            shown = {}
            for depth in range(len(chain)):  # custom properties inherit; of the rules that match, the last wins
                for entry in entries:
                    if set(entry["media"]) <= media and any(matches(s, chain[:depth + 1]) for s in entry["parsed"]):
                        shown.update({t: value(t, entry["input"]) for t in entry["include"] or depends})
            wanted = {n: next((e[ds.attribute(n)] for e in reversed(chain) if ds.attribute(n) in e), system[n])
                      for n in names}
            self.assertEqual(shown, {t: value(t, wanted) for t in depends}, (chain, system))

    def test_css_structure(self):
        resolved = json.loads(self.read("json/tokens.json"))
        entries, varying = ds.css_entries(resolved)
        rules = css_rules(self.read("css/tokens.css"))
        self.assertEqual(len(rules), len(entries))
        for (media, selector, declarations), entry in zip(rules, entries):
            self.assertEqual(media, " and ".join(entry["media"]) or None)
            self.assertEqual(selector, f":where({', '.join(entry['selectors'])})")
            self.assertEqual(declarations.get("color-scheme"), entry["scheme"])
            names = {n for n in declarations if n.startswith("--ds-")}
            wanted = entry["include"]
            wanted = resolved["permutations"][0]["tokens"] if wanted is None else wanted
            expected = {"--ds-" + i.replace(".", "-") for i in wanted}
            self.assertLessEqual(expected, names)  # typography adds -font-size and the like
            self.assertTrue(all(any(n == e or n.startswith(e + "-") for e in expected) for n in names))
        dark = next(r for r in rules if r[0] == "(prefers-color-scheme: dark)" and "data-contrast" not in r[1])
        self.assertEqual(dark[1], ":where(:root:not([data-theme]))")
        self.assertTrue(any(r[0] and ":not([data-theme]):not([data-theme] *)" in r[1] for r in rules))
        attribute = next(r for r in rules if r[1] == ':where([data-theme="dark"])')
        self.assertEqual(dark[2], attribute[2], "attribute and system setting give the same values")
        self.assertNotEqual(dark[2]["--ds-surface-default"], rules[0][2]["--ds-surface-default"])

    def test_color_scheme_only_for_light_and_dark(self):
        colours = {"light": "#ffffff", "dark": "#000000", "x-sepia": "#f4ecd8"}
        resolved = {
            "modifiers": {"colorScheme": {"contexts": list(colours), "default": "light"}},
            "permutations": [{"input": {"colorScheme": c}, "tokens": {
                "surface.default": {"$type": "color", "$value": srgb(value)}}} for c, value in colours.items()],
        }
        entries, _ = ds.css_entries(resolved)
        schemes = {e["input"]["colorScheme"]: e["scheme"] for e in entries}
        self.assertEqual(schemes, {"light": "light", "dark": "dark", "x-sepia": None})

    def test_catalog_uses_the_default_permutation_and_the_brand_fonts(self):
        catalog = self.read("catalog/index.html")
        self.assertIn('@font-face{font-family:"Example Sans";font-style:normal;font-weight:400;', catalog)
        self.assertIn('url("../fonts/woff2/example-sans-regular.woff2") format("woff2")', catalog)
        self.assertNotIn("http", catalog.replace("http-equiv", ""))
        text = lambda size: {"$type": "typography", "$value": {
            "fontFamily": ["Example Sans", "sans-serif"], "fontSize": {"value": size, "unit": "px"},
            "fontWeight": 400, "lineHeight": 1.5}}
        resolved = {
            "modifiers": {"density": {"contexts": ["compact", "comfortable"], "default": "comfortable"}},
            "permutations": [{"input": {"density": "compact"}, "tokens": {"text.body": text(14)}},
                             {"input": {"density": "comfortable"}, "tokens": {"text.body": text(16)}}],
        }
        page = ds.build_catalog({"release": "example-co/design-system"}, "1.0.0", resolved,
                                {"level": "AA", "pairs": []}, None)
        self.assertIn("Default permutation: density=comfortable.", page)
        self.assertIn('font-family:&quot;Example Sans&quot;, sans-serif;font-size:16px', page)

    def test_flat_values(self):
        ts = self.read("ts/tokens.ts")
        self.assertIn('"contentMuted": "#14213db8"', ts)  # ink at 72 %, alpha kept
        self.assertIn('"surfaceScrim": "#00000080"', ts)  # black at 50 %, not grey
        self.assertIn('"color": "#0000001a"', ts)  # the shadow colour at 10 %
        self.assertIn('"layoutContentMax": 1152', ts)  # 72rem
        self.assertIn('"durationBase": 200', ts)  # 0.2s
        self.assertIn('"spaceSection": 64', ts)
        self.assertIn('"easingStandard": [\n        0.2,', ts)
        tokens = json.loads(self.read("json/tokens.json"))["permutations"][0]["tokens"]
        title = ds.flat(tokens["text.title-1"], json.loads(self.read("json/fonts.json")))
        self.assertEqual(title, {"fontFamily": "example-sans-bold", "fontSize": 32,
                                 "fontWeight": 700, "lineHeight": 40, "letterSpacing": 0})

    def test_fonts_and_manifest(self):
        fonts = json.loads(self.read("json/fonts.json"))
        # Read from the brand manifest; Example Serif may not be redistributed and has no file.
        self.assertEqual([(f["family"], f["weight"], f["file"]) for f in fonts["fonts"]],
                         [("Example Sans", 400, "fonts/woff2/example-sans-regular.woff2"),
                          ("Example Sans", 700, "fonts/woff2/example-sans-bold.woff2")])
        for font in fonts["fonts"]:
            self.assertTrue((self.dist / font["file"]).is_file())
        self.assertTrue((self.dist / "fonts" / "LicenseRef-Example-Font.txt").is_file())
        faces = self.read("css/fonts.css")
        sources = re.findall(r'url\("([^"]+)"\)', faces)
        self.assertEqual(len(sources), 2, faces)
        for source in sources:  # relative to css/fonts.css
            self.assertTrue((self.dist / "css" / source).resolve().is_file(), source)
        self.assertEqual(self.read("brand/RIGHTS.md"),
                         (FIXTURE / "external" / "brand" / "RIGHTS.md").read_text())
        manifest = json.loads(self.read("manifest.json"))
        self.assertEqual(ds.manifest_problems(manifest), [])
        self.assertEqual((manifest["name"], manifest["version"]), ("example-co/design-system", "1.0.0"))
        self.assertEqual(manifest["standard"]["name"], "openconventions/design-system-base")
        self.assertEqual(ds.oc_release.verify(self.dist), [])
        self.assertIn("catalog/index.html", manifest["files"])

    def test_office_fonts_stay_out_and_subsets_keep_their_range(self):
        ds_dir = self.copy()
        brand = ds_dir / "external" / "brand"
        (brand / "LICENSES" / "LicenseRef-Example-Font.txt").write_text("The general text\n")

        def change(manifest):
            shipped = [f for f in manifest["fonts"] if f.get("redistribute", True)]
            shipped[0]["unicodeRange"] = "U+0000-00FF"
            shipped[1]["web"] = False
            for asset in manifest["assets"].values():
                asset.pop("minWidth")  # optional since brand-base 0.3

        rerelease(brand, change)
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        dist = ds_dir / "dist"
        self.assertEqual([f["file"] for f in json.loads((dist / "json/fonts.json").read_text())["fonts"]],
                         ["fonts/woff2/example-sans-regular.woff2"])
        css = (dist / "css/fonts.css").read_text()
        self.assertEqual(css.count("@font-face"), 1)
        self.assertIn(";unicode-range:U+0000-00FF}", css)
        self.assertFalse((dist / "fonts/woff2/example-sans-bold.woff2").exists())
        self.assertEqual((dist / "LICENSES/LicenseRef-Example-Font.txt").read_text(), "The general text\n")

    def test_font_values_are_checked_and_escaped(self):
        manifest = json.loads((FIXTURE / "external" / "brand" / "manifest.json").read_text())
        self.assertEqual(ds.font_problems(manifest), [])
        fonts = manifest["fonts"]
        shipped = next(f for f in fonts if f.get("redistribute", True))
        bad = [{**shipped, "style": "italic;color:red"}, {**shipped, "weight": "bold"},
               {**shipped, "weight": 2000}, {**shipped, "weight": "100 900"}]
        problems = ds.font_problems({**manifest, "fonts": bad})
        self.assertEqual(len(problems), 3, problems)
        self.assertIn("style 'italic;color:red' is not one of", problems[0])
        self.assertIn("weight 'bold' is not 1 … 1000", problems[1])
        self.assertIn("weight 2000 is not 1 … 1000", problems[2])
        files = {k: v for k, v in manifest["files"].items() if k != "RIGHTS.md"}
        self.assertIn("ships fonts but has no RIGHTS.md",
                      ds.font_problems({**manifest, "files": files})[0])
        evil = 'Evil</style><script>"x\\'
        faces = ds.font_faces({"fonts": [{**shipped, "family": evil, "weight": 400}]}, "../")
        self.assertNotIn("<", faces[0])
        self.assertIn(r'font-family:"Evil\3c /style\3e \3c script\3e \22 x\5c "', faces[0])
        text = {"$type": "typography", "$value": {
            "fontFamily": [evil, "sans-serif"], "fontSize": {"value": 16, "unit": "px"},
            "fontWeight": '700"><script>', "lineHeight": 1.5}}
        resolved = {"modifiers": {}, "permutations": [{"input": {}, "tokens": {"text.body": text}}]}
        page = ds.build_catalog({"release": "example-co/design-system"}, "1.0.0", resolved,
                                {"level": "AA", "pairs": []}, {"fonts": [{**shipped, "family": evil}]})
        self.assertNotIn("<script>", page)
        self.assertNotIn("</style><", page)
        self.assertIn("font-weight:400;", page, "an invalid weight is not written into CSS")

    def test_flat_gradients_have_hex_stops(self):
        gradient = {"$type": "gradient", "$value": [
            {"color": srgb("#000000", 0.5), "position": 0},
            {"color": srgb("#ffffff"), "position": 1}]}
        self.assertEqual(ds.flat(gradient, None), [{"color": "#00000080", "position": 0},
                                                   {"color": "#ffffff", "position": 1}])

    @unittest.skipIf(os.geteuid() == 0, "root removes read-only folders")
    def test_build_reports_a_folder_it_cannot_replace(self):
        locked = Path(self.tmp.name) / "locked"
        out = locked / "release"
        out.mkdir(parents=True)
        (out / "manifest.json").write_text('{"name": "example-co/design-system"}\n')
        locked.chmod(0o500)
        try:
            code, _, err = run("build", FIXTURE, "--out", out)
        finally:
            locked.chmod(0o700)
        self.assertEqual(code, 1)
        self.assertIn(f"error: {out}: cannot replace it: ", err)
        self.assertEqual([p.name for p in out.iterdir()], ["manifest.json"], "the earlier release stays")

    def test_a_build_keeps_files_that_somebody_added_to_the_release(self):
        ds_dir = self.copy()
        self.assertEqual(run("build", ds_dir)[0], 0)
        (ds_dir / "dist" / "notes.md").write_text("mine\n")
        (ds_dir / "dist" / ".DS_Store").write_text("")
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("error: dist: holds files that are no part of the release and would be lost: notes.md\n", err)
        self.assertTrue((ds_dir / "dist" / "notes.md").exists())
        (ds_dir / "dist" / "notes.md").unlink()
        edit(ds_dir / ds.CONFIG, lambda d: d.update(outputs=["json", "contrast", "ts"]))
        self.assertEqual(run("build", ds_dir)[0], 0, "a file of the earlier release goes without a question")
        self.assertFalse((ds_dir / "dist" / "css" / "tokens.css").exists())

    def test_an_interrupted_build_leaves_the_earlier_release(self):
        ds_dir = self.copy()
        self.assertEqual(run("build", ds_dir)[0], 0)

        def interrupted(_, target, *args, **options):
            Path(target).mkdir()
            (Path(target) / "part").write_text("")
            raise KeyboardInterrupt
        with mock.patch.object(shutil, "copytree", interrupted), self.assertRaises(KeyboardInterrupt):
            run("build", ds_dir)
        self.assertEqual(ds.oc_release.verify(ds_dir / "dist"), [])
        self.assertEqual(run("build", ds_dir)[0], 0)
        self.assertEqual([p.name for p in ds_dir.glob(".dist*")], [], "nothing is left next to it")

    def test_builds_are_deterministic_and_check_detects_drift(self):
        other = Path(self.tmp.name) / "again"
        self.assertEqual(run("build", FIXTURE, "--out", other)[0], 0)
        self.assertEqual(ds.differences(self.dist, other), [])
        self.assertEqual(run("build", FIXTURE, "--out", other, "--check")[0], 0)
        (other / "css" / "tokens.css").write_text("/* edited */\n")
        code, _, err = run("build", FIXTURE, "--out", other, "--check")
        self.assertEqual(code, 1)
        self.assertIn("css/tokens.css: differs from a fresh build", err)

    def vendored(self):
        """A copy of the fixture with this base's release in external/design-system-base and
        the Terrazzo of this repository in .ds-tools/, as `ds.py install` leaves it."""
        consumer = self.copy()
        base = consumer / "external" / "design-system-base"
        loader = importlib.machinery.SourceFileLoader("build", str(ROOT / "scripts" / "build"))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader("build", loader))
        loader.exec_module(module)
        module.build(base)  # what scripts/build writes to dist/
        tools = consumer / ds.DS_TOOLS
        tools.mkdir()
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(ROOT / name, tools / name)
        (tools / "node_modules").symlink_to(ROOT / "node_modules")
        return consumer, base

    def run_vendored(self, base, *args):
        return subprocess.run([sys.executable, base / "tools" / "ds.py", *map(str, args)],
                              capture_output=True, text=True)

    def test_the_vendored_base_release_builds_a_design_system(self):
        consumer, base = self.vendored()
        edit(consumer / ds.CONFIG, lambda d: d.update(cssPrefix="ex"))
        built = self.run_vendored(base, "build", consumer, "--out", consumer / "dist")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIn("--ex-content-default:", (consumer / "dist" / "css" / "tokens.css").read_text())
        self.assertEqual(ds.oc_release.verify(base), [])
        self.assertEqual(ds.oc_release.verify(consumer / "dist"), [])
        # The base ships the manifest schema of brand-base and checks brand releases with it.
        self.assertFalse((base / "external").exists())
        self.assertEqual((base / "schemas" / "brand-base" / "v1" / "manifest.schema.json").read_bytes(),
                         (ROOT / "external" / "brand-base" / "schemas" / "v1" /
                          "manifest.schema.json").read_bytes())
        rerelease(consumer / "external" / "brand", lambda m: m.pop("usage"))
        checked = self.run_vendored(base, "check", consumer)
        self.assertEqual(checked.returncode, 1, checked.stderr)
        self.assertIn("manifest.json: (root): 'usage' is a required property", checked.stderr)

    def test_a_terrazzo_that_came_with_a_commit_is_never_run(self):
        consumer, base = self.vendored()
        self.assertFalse(ds.tracked(consumer, ds.DS_TOOLS))  # no repository here
        git = shutil.which("git")
        subprocess.run([git, "init", "-q", consumer], check=True)
        self.assertFalse(ds.tracked(consumer, ds.DS_TOOLS))
        subprocess.run([git, "-C", consumer, "add", "-f", ds.DS_TOOLS + "/package.json"], check=True)
        checked = self.run_vendored(base, "check", consumer)
        self.assertEqual(checked.returncode, 2, checked.stderr)
        self.assertIn("error: .ds-tools: is in Git; its code must come from `install`", checked.stderr)

    def test_a_wrong_terrazzo_or_lock_or_base_is_refused(self):
        consumer, base = self.vendored()
        tools = consumer / ds.DS_TOOLS
        (tools / "node_modules").unlink()
        for package, version in ds.pinned().items():
            meta = tools / "node_modules" / package / "package.json"
            meta.parent.mkdir(parents=True)
            found = "2.10.0" if package == "@terrazzo/token-tools" else version
            meta.write_text(json.dumps({"name": package, "version": found}))
        checked = self.run_vendored(base, "check", consumer)
        self.assertEqual(checked.returncode, 2, "the tool cannot run with another Terrazzo")
        self.assertIn("@terrazzo/token-tools is 2.10.0, the base pins 2.11.0", checked.stderr)
        self.assertIn("ds.py install", checked.stderr)
        (tools / "package-lock.json").write_text("{}\n")
        checked = self.run_vendored(base, "check", consumer)
        self.assertIn("error: .ds-tools/package-lock.json: differs from the base's package-lock.json",
                      checked.stderr)
        (base / "vocabulary" / "v1.json").write_text("{}\n")
        checked = self.run_vendored(base, "check", consumer)
        self.assertIn("vocabulary/v1.json: content differs from the manifest", checked.stderr)

    def test_install_copies_the_pins_and_runs_npm_ci(self):
        ds_dir = Path(self.tmp.name) / "install"
        bin_dir = Path(self.tmp.name) / "fake-bin"
        bin_dir.mkdir()
        npm = bin_dir / "npm"  # writes node_modules as the lock pins it, offline
        npm.write_text(
            f"#!{sys.executable}\n"
            "import json, pathlib, sys\n"
            "pathlib.Path('args').write_text(' '.join(sys.argv[1:]))\n"
            "for key, meta in json.loads(pathlib.Path('package-lock.json').read_text())['packages'].items():\n"
            "    if key.startswith('node_modules/'):\n"
            "        path = pathlib.Path(key) / 'package.json'\n"
            "        path.parent.mkdir(parents=True, exist_ok=True)\n"
            "        path.write_text(json.dumps({'version': meta['version']}))\n"
        )
        npm.chmod(0o755)
        path = os.environ["PATH"]
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{path}"
        try:
            code, out, err = run("install", ds_dir)
        finally:
            os.environ["PATH"] = path
        self.assertEqual(code, 0, err)
        tools = ds_dir / ds.DS_TOOLS
        self.assertEqual((tools / "args").read_text(), "ci --ignore-scripts --include=dev --workspaces=false --no-audit --no-fund")
        for name in ("package.json", "package-lock.json"):
            self.assertEqual((tools / name).read_bytes(), (ROOT / name).read_bytes())
        self.assertEqual((tools / ".gitignore").read_text().splitlines()[-1], "*")
        self.assertEqual(ds.check_modules(tools / "node_modules"), [])

    def test_build_refuses_to_replace_foreign_folders_or_sources(self):
        ds_dir = self.copy()
        foreign = Path(self.tmp.name) / "foreign"
        (foreign / "notes").mkdir(parents=True)
        other = Path(self.tmp.name) / "other-release"
        other.mkdir()
        (other / "manifest.json").write_text('{"name": "example-co/brand"}\n')
        cases = {
            foreign: "holds no release",
            other: "holds the release 'example-co/brand'",
            ds_dir: "holds no release",
            ds_dir / "src" / "dist": "lies inside",
            ds_dir / "external" / "brand" / "dist": "lies inside",
            ROOT / "tests" / "never-written": "lies inside",
        }
        for out, message in cases.items():
            code, _, err = run("build", ds_dir, "--out", out)
            self.assertEqual(code, 1, out)
            self.assertIn(message, err, out)
        # An earlier release of the same name around the sources is still refused.
        (ds_dir / "manifest.json").write_text('{"name": "example-co/design-system"}\n')
        code, _, err = run("build", ds_dir, "--out", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("is or contains the source", err)
        self.assertTrue((ds_dir / "design-system.json").is_file())
        self.assertTrue((foreign / "notes").is_dir())
        self.assertFalse((ds_dir / "src" / "dist").exists())
        self.assertFalse((ROOT / "tests" / "never-written").exists())

    def test_version_must_be_semver_next_to_the_configuration(self):
        ds_dir = self.copy()
        (ds_dir / "VERSION").write_text("1\u0661.0.0\n")  # a non-ASCII digit
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("VERSION", err)
        (ds_dir / "VERSION").write_text("1.0\n")
        for command in (["check", ds_dir], ["build", ds_dir, "--out", ds_dir / "dist"]):
            code, _, err = run(*command)
            self.assertEqual(code, 1, command[0])
            self.assertIn("'1.0' is not a semantic version", err)
        (ds_dir / "VERSION").unlink()
        (ds_dir.parent / "VERSION").write_text("1.0.0\n")
        try:
            code, _, err = run("build", ds_dir, "--out", ds_dir / "dist")
        finally:
            (ds_dir.parent / "VERSION").unlink()
        self.assertEqual(code, 1, "a VERSION above the design system is not used")
        self.assertIn("no VERSION file next to design-system.json", err)

    # extension points

    def test_own_names_must_be_listed_in_extensions(self):
        ds_dir = self.copy()
        (ds_dir / ds.EXTENSIONS).unlink()
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 0, err)  # a warning: the list documents, nothing breaks without it
        self.assertIn("warning: content.on-x-loyalty: the own name 'x-loyalty' is not listed with "
                      "a reason in extensions.md", err)
        (ds_dir / ds.EXTENSIONS).write_text(
            "# Extensions\n\nFree text about x-loyalty is no entry.\n\n"
            "- `x-loyalty`: the loyalty programme's colour\n"
            "- x-retired: no longer used\n"
            "- `x-twice`: once\n- x-twice: twice\n"
            "- `x-bare`\n- x-dash – no colon\n- `X-Upper`: wrong case\n")
        listed, problems = ds.read_extensions(ds_dir)
        self.assertEqual(sorted(listed), ["X-Upper", "x-bare", "x-dash", "x-loyalty", "x-retired",
                                          "x-twice"])
        self.assertEqual([p.split(": ", 2)[-1].split(" (")[0] for p in problems],
                         ["listed twice", "needs a reason", "needs a reason", "not an own name"])
        # A reason may start or continue on indented lines; a blank line ends the entry.
        (ds_dir / ds.EXTENSIONS).write_text(
            "- `x-loyalty`: the loyalty programme's colour,\n  which no intent means\n"
            "- `x-later`:\n  a reason on the next line\n- `x-none`:\n\n  not a continuation\n"
            "- x-colonless\n  is no reason\n")
        listed, problems = ds.read_extensions(ds_dir)
        self.assertEqual(listed["x-loyalty"], "the loyalty programme's colour, which no intent means")
        self.assertEqual(listed["x-later"], "a reason on the next line")
        self.assertEqual([p.split(": ")[1] for p in problems], ["x-none", "x-colonless"])
        (ds_dir / ds.EXTENSIONS).write_text(
            "- `x-loyalty`: the loyalty programme's colour\n- x-retired: no longer used\n")
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn("warning: extensions.md: x-retired is listed but not used", err)
        # Own modifiers, own contexts, variants, states and scale steps count too.
        modifiers = {"x-season": {"contexts": ["summer", "x-winter"], "default": "summer"},
                     "colorScheme": {"contexts": ["light", "x-sepia"], "default": "light"}}
        used = ds.own_names(["surface.raised.x-glass.hover", "font.weight.x-black",
                             "action.default.x-dragged", "space.4"], modifiers, "x-")
        self.assertEqual(sorted(used), ["x-black", "x-dragged", "x-glass", "x-season", "x-sepia",
                                        "x-winter"])

    def test_own_system_settings_switch_own_contexts(self):
        ds_dir = self.copy()
        glass = {"surface": {"raised": {"$type": "color", "$value": srgb("#eeeeee")}}}

        def add(resolver):
            resolver["modifiers"]["x-transparency"] = {
                "contexts": {"full": [], "reduced": [glass]}, "default": "full"}
            resolver["modifiers"]["contrast"]["contexts"]["x-less"] = []
            resolver["resolutionOrder"].append({"$ref": "#/modifiers/x-transparency"})

        edit(ds_dir / "src" / "example.resolver.json", add)
        with (ds_dir / ds.EXTENSIONS).open("a") as extensions:
            extensions.write("- `x-transparency`: frosted panels for kiosks\n"
                             "- `x-less`: softer contrast on request of the system\n")
        settings = {"x-transparency": {"reduced": "(prefers-reduced-transparency: reduce)"},
                    "contrast": {"x-less": "(prefers-contrast: less)"}}
        edit(ds_dir / ds.CONFIG, lambda d: d.update(systemSettings=settings))
        code, _, err = run("build", ds_dir, "--out", ds_dir / "dist")
        self.assertEqual(code, 0, err)
        css = (ds_dir / "dist" / "css" / "tokens.css").read_text()
        self.assertIn("@media (prefers-reduced-transparency: reduce) {", css)
        self.assertIn("@media (prefers-contrast: less) {", css)
        self.assertIn('[data-x-transparency="reduced"]', css)
        # Platforms without CSS read the same system settings from json/tokens.json.
        tokens = json.loads((ds_dir / "dist" / "json" / "tokens.json").read_text())
        self.assertEqual(tokens["systemSettings"], {
            "colorScheme": {"light": "(prefers-color-scheme: light)",
                            "dark": "(prefers-color-scheme: dark)"},
            "contrast": {"high": "(prefers-contrast: more)", "x-less": "(prefers-contrast: less)"},
            "x-transparency": {"reduced": "(prefers-reduced-transparency: reduce)"}})
        bad = {"colorScheme": {"dark": "(prefers-color-scheme: dark)"},
               "x-transparency": {"full": "(prefers-reduced-transparency: no-preference)"},
               "motion": {"reduced": "(prefers-reduced-motion: reduce)"},
               "contrast": {"x-less": "(prefers-reduced-transparency: no-preference)",
                            "x-dim": "(prefers-color-scheme: dark)"}}
        edit(ds_dir / ds.CONFIG, lambda d: d.update(systemSettings=bad))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        at = "error: design-system.json#/systemSettings/"
        self.assertIn(f"{at}colorScheme/dark: only an own modifier, an own context", err)
        self.assertIn(f"{at}x-transparency/full: the default context needs no", err)
        self.assertIn(f"{at}motion/reduced: no such modifier context", err)
        # No media feature switches two contexts: neither a fixed nor another own one.
        self.assertIn(f"{at}contrast/x-dim: (prefers-color-scheme: dark) already "
                      "switches colorScheme=dark", err)
        self.assertIn(f"{at}contrast/x-less: (prefers-reduced-transparency: "
                      "no-preference) already switches x-transparency=full", err)
        edit(ds_dir / ds.CONFIG, lambda d: d.update(
            systemSettings={"x-transparency": {"reduced": "screen{} body"}}))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("systemSettings/x-transparency/reduced", err)

    def test_licences_travel_with_the_release(self):
        self.assertEqual(self.read("LICENSES/LicenseRef-Example-Co.txt"),
                         (FIXTURE / "LICENSES" / "LicenseRef-Example-Co.txt").read_text())
        self.assertEqual(self.read("LICENSES/LicenseRef-Example-Font.txt"),
                         (FIXTURE / "external" / "brand" / "fonts" / "LicenseRef-Example-Font.txt")
                         .read_text())
        self.assertTrue((self.dist / "fonts" / "LicenseRef-Example-Font.txt").is_file())
        self.assertFalse((self.dist / "LICENSES" / "LicenseRef-Example-Proprietary.txt").exists(),
                         "a font that is not shipped brings no licence text")
        reuse = self.read("REUSE.toml")
        self.assertIn('SPDX-FileCopyrightText = "2026 Example Co"\n'
                      'SPDX-License-Identifier = "LicenseRef-Example-Co"', reuse)
        self.assertIn('path = ["fonts/LicenseRef-Example-Font.txt", '
                      '"fonts/woff2/example-sans-bold.woff2", '
                      '"fonts/woff2/example-sans-regular.woff2"]\n'
                      'SPDX-FileCopyrightText = "2026 Example Type Studio"\n'
                      'SPDX-License-Identifier = "LicenseRef-Example-Font"', reuse)
        self.assertIn('path = ["brand/RIGHTS.md"]\nSPDX-FileCopyrightText = "2026 Example Co"\n'
                      'SPDX-License-Identifier = "LicenseRef-Example-Co-Brand"', reuse)
        self.assertEqual(self.read("LICENSES/LicenseRef-Example-Co-Brand.txt"),
                         (FIXTURE / "external" / "brand" / "LICENSES" /
                          "LicenseRef-Example-Co-Brand.txt").read_text())
        fonts = json.loads(self.read("json/fonts.json"))
        self.assertEqual((fonts["brand"]["licence"], fonts["brand"]["copyright"]),
                         ("LicenseRef-Example-Co-Brand", "2026 Example Co"))
        self.assertEqual({f["copyright"] for f in fonts["fonts"]}, {"2026 Example Type Studio"})
        self.assertIn("REUSE.toml", json.loads(self.read("manifest.json"))["files"])
        ds_dir = self.copy()
        edit(ds_dir / ds.CONFIG, lambda d: d.update(licence="MIT"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("licence MIT: no licence text", err)
        edit(ds_dir / ds.CONFIG, lambda d: (d.pop("licence"), d.update(licence="MIT OR Apache-2.0")))
        code, _, err = run("check", ds_dir)
        self.assertIn("error: design-system.json#/licence: 'MIT OR Apache-2.0' does not match", err)
        edit(ds_dir / ds.CONFIG, lambda d: d.pop("licence"))
        code, _, err = run("check", ds_dir)
        self.assertIn("'licence' is a required property", err)
        self.assertEqual(reuse_lint(self.dist), "")

    def test_a_brand_that_ships_fonts_names_its_licences(self):
        manifest = json.loads((FIXTURE / "external" / "brand" / "manifest.json").read_text())
        self.assertEqual(ds.font_problems(manifest), [])
        fonts = [{k: v for k, v in f.items() if k != "copyright"} for f in manifest["fonts"]]
        files = {k: v for k, v in manifest["files"].items()
                 if k != "LICENSES/LicenseRef-Example-Co-Brand.txt"}
        cases = {
            "no licence text LICENSES/LicenseRef-Example-Co-Brand.txt": {**manifest, "files": files},
            "Example Sans: a shipped font needs its copyright": {**manifest, "fonts": fonts},
        }
        for expected, case in cases.items():
            with self.subTest(expected):
                self.assertIn(expected, "\n".join(ds.font_problems(case)))
        # The form of the brand's licence and copyright is the manifest schema's of brand-base.
        for expected, case in {
            "licence: None is not of type 'string'": {**manifest, "licence": None},
            "copyright: ' ' does not match": {**manifest, "copyright": " "},
        }.items():
            with self.subTest(expected):
                self.assertIn(expected, "\n".join(p.message for p in ds.brand_manifest_problems(case)))
        # A brand without shipped fonts gives nothing to the release and needs neither.
        bare = {**manifest, "fonts": [f for f in manifest["fonts"] if f.get("redistribute") is False],
                "files": {k: v for k, v in manifest["files"].items() if not k.startswith("fonts/")}}
        bare.pop("licence"), bare.pop("copyright")
        self.assertEqual(ds.font_problems(bare), [])
        ds_dir = self.copy()
        rerelease(ds_dir / "external" / "brand", lambda m: m.pop("copyright"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("manifest.json: (root): 'copyright' is a required property", err)

    def test_a_copyright_may_name_several_holders(self):
        for good in ("2026 Example Co", ["2026 Example Co", "2025 Example Type Studio"]):
            self.assertTrue(ds.copyright_ok(good), good)
        for bad in ("", " ", "two\nlines", [], ["2026 Example Co", " "], [1], None):
            self.assertFalse(ds.copyright_ok(bad), bad)
        ds_dir = self.copy()
        studios = ["2026 Example Type Studio", "2024 Example Letter Works"]

        def several(manifest):
            manifest["copyright"] = ["2026 Example Co", "2026 Example Co brand team"]
            for font in manifest["fonts"]:
                if "copyright" in font:
                    font["copyright"] = studios

        rerelease(ds_dir / "external" / "brand", several)
        edit(ds_dir / ds.CONFIG, lambda d: d.update(copyright=["2026 Example Co", "2026 Example Ltd"]))
        out = ds_dir / "dist"
        code, _, err = run("build", ds_dir, "--out", out)
        self.assertEqual(code, 0, err)
        reuse = (out / "REUSE.toml").read_text()
        for holders in (["2026 Example Co", "2026 Example Ltd"], studios,
                        ["2026 Example Co", "2026 Example Co brand team"]):
            self.assertIn(f"SPDX-FileCopyrightText = {json.dumps(holders)}\n", reuse)
        self.assertEqual(reuse_lint(out), "")
        edit(ds_dir / ds.CONFIG, lambda d: d.update(copyright=["2026 Example Co", " "]))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("error: design-system.json#/copyright:", err)
        edit(ds_dir / ds.CONFIG, lambda d: d.update(copyright="2026 Example Co"))
        rerelease(ds_dir / "external" / "brand", lambda m: m.update(copyright=[]))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        # Of the forms a copyright may take, the error names the one closest to the value.
        self.assertIn("manifest.json: copyright: [] should be non-empty", err)

    def test_the_base_release_carries_its_licences(self):
        _, base = self.vendored()
        for licence in ("Apache-2.0", "CC-BY-4.0"):
            self.assertEqual((base / "LICENSES" / f"{licence}.txt").read_bytes(),
                             (ROOT / "LICENSES" / f"{licence}.txt").read_bytes())
        self.assertIn('path = ["vocabulary/**", "spec/**", "docs/**", "CHANGELOG.md"]',
                      (base / "REUSE.toml").read_text())
        # The release carries its documentation: version, changelog and specification.
        # The links into external/common/spec/ of the repository go to spec/common/ of the release.
        for name in ("VERSION", "CHANGELOG.md", "spec/README.md", "spec/vocabulary.md"):
            source = (ROOT / name).read_bytes().replace(b"../external/common/spec/", b"common/")
            self.assertEqual((base / name).read_bytes(), source, name)
        for name in ("spec/common/releases.md", "spec/common/tooling.md"):
            self.assertIn(b"> Copy of `spec/", (base / name).read_bytes(), name)
        # The documentation of the reference tool, with its links to common into spec/common/.
        source = (ROOT / "docs/reference-tool.md").read_bytes()
        self.assertEqual((base / "docs/reference-tool.md").read_bytes(),
                         source.replace(b"../external/common/spec/", b"../spec/common/"))
        self.assertEqual(ds.oc_release.verify(base), [])
        self.assertEqual(reuse_lint(base), "")

    def embedded(self):
        """A product embedding the fixture in design/, with its brand built into dist/brand/ and
        its licence in the product's LICENSES/."""
        product = Path(self.tmp.name) / f"product-{self.id().rsplit('.', 1)[-1]}"
        design = product / "design"
        shutil.copytree(FIXTURE, design)
        (product / "dist").mkdir()
        (design / "external" / "brand").rename(product / "dist" / "brand")
        (design / "external").rmdir()
        (design / "LICENSES").rename(product / "LICENSES")
        edit(design / ds.CONFIG, lambda d: d.update(placement="embedded", brand="../dist/brand/"))
        edit(design / "src" / "example.resolver.json", lambda r: r["sets"]["brand"].update(
            sources=[{"$ref": "../../dist/brand/tokens/tokens.json"}]))
        return product, design

    def test_an_embedded_design_system_builds_into_dist_design_system(self):
        product, design = self.embedded()
        (product / "VERSION").write_text("9.9.9\n")  # the product's own version is not read
        code, out, err = run("build", design)
        self.assertEqual(code, 0, err)
        release = product / "dist" / "design-system"
        self.assertIn(f"build: {release}:", out)
        manifest = json.loads((release / "manifest.json").read_text())
        self.assertEqual(manifest["version"], "1.0.0", "the version comes from design/VERSION")
        self.assertTrue((release / "LICENSES" / "LicenseRef-Example-Co.txt").is_file())
        self.assertEqual(ds.oc_release.verify(product / "dist" / "brand"), [])
        self.assertEqual(run("build", design, "--check")[0], 0)
        # A brand modifier reads the brand built into the product's dist/brand/ too.
        self.brand_modifier(design, "../../dist/brand/tokens/tokens.json")
        code, out, err = run("check", design)
        self.assertEqual(code, 0, err)
        self.assertIn("8 permutation(s)", out)
        # An embedded design system lives in design/, and its licence text in the product.
        (product / "LICENSES" / "LicenseRef-Example-Co.txt").unlink()
        code, _, err = run("check", design)
        self.assertIn("no licence text ../LICENSES/LicenseRef-Example-Co.txt", err)
        other = product.parent / f"{product.name}-tokens"
        shutil.copytree(design, other)
        code, _, err = run("check", other)
        self.assertEqual(code, 1)
        self.assertIn("an embedded design system lives in design/ of its product", err)

    def test_an_embedded_design_system_on_a_vendored_separate_brand(self):
        # A product of Example Co that embeds its design system in design/ on the separate brand
        # it vendors into external/brand/, and keeps the release in design/dist/ because its own
        # dist/ is ignored build output.
        product = Path(self.tmp.name) / f"product-{self.id().rsplit('.', 1)[-1]}"
        design = product / "design"
        shutil.copytree(FIXTURE, design)
        (design / "external").rename(product / "external")
        (design / "LICENSES").rename(product / "LICENSES")
        edit(design / ds.CONFIG, lambda d: d.update(placement="embedded", brand="../external/brand/",
                                                    out="dist/"))
        edit(design / "src" / "example.resolver.json", lambda r: r["sets"]["brand"].update(
            sources=[{"$ref": "../../external/brand/tokens/tokens.json"}]))
        code, out, err = run("build", design)
        self.assertEqual(code, 0, err)
        release = design / "dist"
        self.assertIn(f"build: {release}:", out)
        self.assertFalse((product / "dist").exists())
        self.assertEqual(ds.oc_release.verify(release), [])
        self.assertTrue((release / "brand" / "RIGHTS.md").is_file(), "the brand's fonts travel")
        self.assertEqual(run("build", design, "--check")[0], 0)
        # Without out, the release goes to the product's dist/design-system/ as before.
        edit(design / ds.CONFIG, lambda d: d.pop("out"))
        self.assertEqual(ds.default_out(design, ds.load_config(design)),
                         product / "dist" / "design-system")

    def test_terrazzo_from_the_environment_comes_first(self):
        with mock.patch.dict(os.environ, {"DS_NODE_MODULES": str(ROOT / "node_modules")}):
            self.assertEqual(ds.node_modules(FIXTURE), ROOT / "node_modules")
        missing = Path(self.tmp.name) / "no-terrazzo"
        with mock.patch.dict(os.environ, {"DS_NODE_MODULES": str(missing)}):
            code, _, err = run("check", FIXTURE)
        self.assertEqual(code, 2)
        self.assertIn(f"error: DS_NODE_MODULES: {missing} holds no Terrazzo", err)
        # The derivation that builds it ships with the release and reads its package-lock.json.
        nix = (ROOT / "nix" / "terrazzo.nix").read_text()
        self.assertIn("importNpmLock.buildNodeModules", nix)

    def test_a_platform_context_may_follow_a_system_setting(self):
        modifiers = {"platform": {"contexts": ["web", "touch"], "default": "web"}}
        touch = "(pointer: coarse) or (width < 40rem)"
        config = {"systemSettings": {"platform": {"touch": touch}}}
        self.assertEqual(ds.system_setting_problems(config, modifiers, VOCABULARY), [])
        # In the CSS, a condition with `or` keeps its meaning next to another system setting.
        value = lambda n: {"$type": "dimension", "$value": {"value": n, "unit": "px"}}
        entries, _ = ds.css_entries({
            "modifiers": {**modifiers, "contrast": {"contexts": ["standard", "high"], "default": "standard"}},
            "permutations": [{"input": {"platform": p, "contrast": c}, "tokens": {
                "size.target-min": value(24 + 20 * (p == "touch") + 4 * (c == "high"))}}
                for p in ("web", "touch") for c in ("standard", "high")]}, ds.system_settings(config))
        media = [" and ".join(e["media"]) for e in entries]
        self.assertIn(touch, media)
        self.assertIn(f"({touch}) and (prefers-contrast: more)", media)
        schema = json.loads((ROOT / "schemas/v1/config.schema.json").read_text())
        pattern = schema["properties"]["systemSettings"]["additionalProperties"]["additionalProperties"]["pattern"]
        for good in (touch, "(prefers-contrast: more) and (prefers-color-scheme: dark)", "(width >= 40.5rem)"):
            self.assertRegex(good, pattern)
        for bad in ("(a: b), (c: d)", "(a: b) and (c: d) or (e: f)", "(a: b) and", "screen", "(a: b){}"):
            self.assertNotRegex(bad, pattern)
        config = {"systemSettings": {"platform": {"web": "(pointer: fine)"}}}
        self.assertEqual([p.message for p in ds.system_setting_problems(config, modifiers, VOCABULARY)],
                         ["the default context needs no system setting"])

    def test_a_font_with_its_own_licence_text(self):
        ds_dir = self.copy()
        brand = ds_dir / "external" / "brand"
        shutil.copyfile(brand / "fonts" / "LicenseRef-Example-Font.txt", brand / "fonts" / "ofl-example-bold.txt")
        rerelease(brand, lambda m: m["fonts"][1].update(licenceText="fonts/ofl-example-bold.txt"))
        out = ds_dir / "dist"
        code, _, err = run("build", ds_dir, "--out", out)
        self.assertEqual(code, 0, err)
        self.assertTrue((out / "fonts" / "ofl-example-bold.txt").is_file())
        fonts = json.loads((out / "json" / "fonts.json").read_text())["fonts"]
        self.assertEqual(fonts[1]["licenceText"], "fonts/ofl-example-bold.txt")
        self.assertIn('"fonts/ofl-example-bold.txt"', (out / "REUSE.toml").read_text())
        self.assertEqual(reuse_lint(out), "")
        (brand / "fonts" / "ofl-example-bold.txt").unlink()
        rerelease(brand, lambda m: None)
        code, _, err = run("check", ds_dir)
        self.assertIn("no licence text fonts/ofl-example-bold.txt in the release", err)

    def test_a_separate_design_system_builds_into_its_dist_by_default(self):
        ds_dir = self.copy()
        code, out, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn(f"build: {ds_dir / 'dist'}:", out)

    def test_old_field_names_are_one_error_with_the_new_lines(self):
        ds_dir = self.copy()
        edit(ds_dir / ds.CONFIG, lambda d: d.update(
            name=d.pop("release"), title=d.pop("name"), prefix={"css": "shop"}))
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(code, 1)
        self.assertEqual([(f["message"], f["hint"]) for f in json.loads(out)["findings"]], [(
            "name and title and prefix: old field names, from before 0.5.0",
            'write "release": "example-co/design-system", "name": "Example Co design system", '
            '"cssPrefix": "shop" instead of name and title and prefix')])
        edit(ds_dir / ds.CONFIG, lambda d: (d.update(release=d["name"], name=d.pop("title"), cssPrefix="shop"),
                                            d.pop("prefix")))
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn("--shop-content-default:", (ds_dir / "dist/css/tokens.css").read_text())
        edit(ds_dir / ds.CONFIG, lambda d: (d.pop("placement"), d.update(profile="separate")))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("('profile' was unexpected)", err)

    def test_the_example_of_high_contrast_per_scheme_works(self):
        page = (ROOT / "spec/modes.md").read_text().split("## High contrast per colour scheme", 1)[1]
        example = json.loads(page.split("```json\n", 1)[1].split("```", 1)[0])["modifiers"]
        ds_dir = self.copy()

        def add(resolver):
            for name, modifier in example.items():
                for context, sources in modifier["contexts"].items():
                    resolver["modifiers"][name]["contexts"][context] += sources
        edit(ds_dir / "src" / "example.resolver.json", add)
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        lines = {tuple(p["input"].values()): p["tokens"]["border.default"]["$value"].get("hex")
                 for p in json.loads((ds_dir / "dist/json/tokens.json").read_text())["permutations"]}
        gray = json.loads((ds_dir / "src/primitive.json").read_text())["color"]["gray"]
        self.assertEqual([lines["light", "high"], lines["dark", "high"]],
                         [gray[step]["$value"]["hex"] for step in ("900", "50")])

    # deprecation and versions

    def test_the_vocabulary_has_no_version_and_deprecates_names_with_a_replacement(self):
        self.assertNotIn("version", VOCABULARY, "the version is the base release's")
        self.assertEqual(VOCABULARY["deprecated"], {})
        vocabulary = {**VOCABULARY, "deprecated": {"surface.sunken": "surface.canvas"}}
        warnings = ds.deprecated_names(["surface.sunken", "surface.sunken.hover",
                                        "surface.sunkenly", "surface.raised"], vocabulary)
        self.assertEqual([(w.where, w.level) for w in warnings],
                         [("surface.sunken", "warning"), ("surface.sunken.hover", "warning")])
        self.assertIn("rename surface.sunken.hover to surface.canvas.hover", warnings[1].hint)

    def test_deprecated_tokens_reach_every_output(self):
        ds_dir = self.copy()
        edit(ds_dir / "src" / "semantic.json", lambda d: d["radius"]["panel"].update(
            {"$deprecated": "Use radius.control */ instead."}))
        out = ds_dir / "release"
        code, _, err = run("build", ds_dir, "--out", out)
        self.assertEqual(code, 0, err)
        tokens = json.loads((out / "json" / "tokens.json").read_text())
        self.assertEqual(tokens["permutations"][0]["tokens"]["radius.panel"]["$deprecated"],
                         "Use radius.control */ instead.")
        self.assertNotIn("$deprecated", tokens["permutations"][0]["tokens"]["radius.control"])
        ts = (out / "ts" / "tokens.ts").read_text()
        self.assertEqual(ts.count('      /** @deprecated Use radius.control * / instead. */\n'
                                  '      "radiusPanel": '), len(tokens["permutations"]))
        css = (out / "css" / "tokens.css").read_text()
        self.assertRegex(css, r"/\* Deprecated: Use radius.control \* / instead. \*/\n\s+--ds-radius-panel:")
        self.assertEqual(css.count("Deprecated:"), 1, "only in the rule with comments")

    def test_build_since_reports_tokens_removed_without_major_or_deprecation(self):
        ds_dir = self.copy()
        semantic = ds_dir / "src" / "semantic.json"
        edit(semantic, lambda d: d["radius"].pop("panel"))
        code, _, err = run("build", ds_dir, "--out", ds_dir / "next", "--since", self.dist)
        self.assertEqual(code, 1)
        self.assertIn("radius.panel: removed since 1.0.0 without a major version", err)
        self.assertFalse((ds_dir / "next").exists(), "nothing is written")
        (ds_dir / "VERSION").write_text("2.0.0\n")
        code, _, err = run("build", ds_dir, "--out", ds_dir / "next", "--since", self.dist)
        self.assertIn("CHANGELOG.md: has no entry for VERSION 2.0.0", err)
        with (ds_dir / "CHANGELOG.md").open("a") as changelog:
            changelog.write("\n## [2.0.0]\n\n### Removed\n\n- radius.panel.\n")
        code, out, _ = run("build", ds_dir, "--out", ds_dir / "next", "--since", self.dist, "--json")
        self.assertEqual(code, 1)
        self.assertEqual(sorted((f["where"], f["message"]) for f in json.loads(out)["findings"]),
                         [("CHANGELOG.md", "the entry of 2.0.0 has no migration notes, which a "
                           "major version after 1.0.0 needs"),
                          ("radius.panel", "removed without a $deprecated in 1.0.0")])
        # Deprecated in the previous release, removed in a major with migration notes: fine.
        previous = ds_dir / "previous"
        shutil.copytree(self.dist, previous)
        edit(previous / "json" / "tokens.json", lambda d: [
            p["tokens"]["radius.panel"].update({"$deprecated": True}) for p in d["permutations"]])
        code, _, err = run("build", ds_dir, "--out", ds_dir / "next", "--since", previous)
        self.assertEqual(code, 2, "a previous release that was changed proves nothing")
        self.assertIn("it differs from its manifest: json/tokens.json: content differs", err)
        rerelease(previous, lambda manifest: None)
        (ds_dir / "CHANGELOG.md").write_text((ds_dir / "CHANGELOG.md").read_text().replace(
            "### Removed", "### Migration\n\n- Use radius.control.\n\n### Removed"))
        code, _, err = run("build", ds_dir, "--out", ds_dir / "next", "--since", previous)
        self.assertEqual(code, 0, err)
        code, out, _ = run("build", ds_dir, "--since", ds_dir / "missing", "--json")
        self.assertEqual(code, 2, "a --since that is no release is a usage error")
        self.assertEqual(ds.breaking("0.1.0", "0.2.0"), True)
        self.assertEqual(ds.breaking("1.1.0", "1.2.0"), False)

    def test_build_since_finds_every_change_that_breaks_products(self):
        ds_dir = self.copy()
        # The same release again changes nothing, whatever a patch may change.
        edit(ds_dir / "src" / "semantic.json", lambda d: d["space"]["1"].update({"$value": {"value": 5, "unit": "px"}}))
        code, _, err = run("build", ds_dir, "--since", self.dist)
        self.assertEqual(code, 0, err)
        edit(ds_dir / ds.CONFIG, lambda d: d.update(
            cssPrefix="shop", release="example-co/other", outputs=["json", "contrast", "css"]))
        edit(ds_dir / "src" / "semantic.json", lambda d: d["radius"].update(
            control={"$type": "number", "$value": 4, "$description": "Controls"}))

        def fewer_modes(resolver):
            resolver["modifiers"].pop("contrast")
            resolver["resolutionOrder"].remove({"$ref": "#/modifiers/contrast"})
            resolver["modifiers"]["colorScheme"]["default"] = "dark"
        edit(ds_dir / "src" / "example.resolver.json", fewer_modes)
        shutil.rmtree(ds_dir / "dist")
        code, out, _ = run("build", ds_dir, "--since", self.dist, "--json")
        self.assertEqual(code, 1, out)
        errors = [(f["where"], f["message"]) for f in json.loads(out)["findings"] if f["level"] == "error"]
        end = " since 1.0.0 without a major version"
        self.assertEqual(errors, [(where, message + end) for where, message in (
            ("release", "renamed from example-co/design-system to example-co/other"),
            ("cssPrefix", "every CSS variable renamed from --ds-… to --shop-…"),
            ("modifier colorScheme", "default changed from light to dark"),
            ("modifier contrast", "removed"),
            ("radius.control", "$type changed from dimension to number"),
            ("catalog/index.html", "file removed from the release"),
            ("ts/tokens.ts", "file removed from the release"))])
        self.assertFalse((ds_dir / "dist").exists())
        before = {"name": "x", "prefix": None, "files": {"LICENSES/MIT.txt"}, "tokens": {}, "modifiers": {
            "colorScheme": {"contexts": ["light", "dark"], "default": "light"}}}
        after = {**before, "files": set(), "modifiers": {"colorScheme": {"contexts": ["light"], "default": "light"}}}
        self.assertEqual([change[:2] for change in ds.breaking_changes(before, after)],
                         [("modifier colorScheme", "context dark removed")])
        # A major version with migration notes may do all of it.
        (ds_dir / "VERSION").write_text("2.0.0\n")
        with (ds_dir / "CHANGELOG.md").open("a") as changelog:
            changelog.write("\n## [2.0.0]\n\n### Migration\n\n- Everything is new.\n")
        code, _, err = run("build", ds_dir, "--since", self.dist)
        self.assertEqual(code, 0, err)

    def test_the_version_needs_an_entry_in_the_changelog(self):
        ds_dir = self.copy()
        changelog = ds_dir / "CHANGELOG.md"
        changelog.write_text(changelog.read_text().replace("## [1.0.0] - 2026-01-15", "## [0.9.0]"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn("warning: CHANGELOG.md: has no entry for VERSION 1.0.0; build fails without it", err)
        code, _, err = run("build", ds_dir, "--out", ds_dir / "next")
        self.assertEqual(code, 1)
        self.assertIn("error: CHANGELOG.md: has no entry for VERSION 1.0.0\n", err)
        changelog.unlink()
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(json.loads(out)["findings"][0]["where"], "CHANGELOG.md")
        self.assertIn("## [1.0.0]", json.loads(out)["findings"][0]["hint"])

    def test_contrast_uses_the_shipped_hex(self):
        # Components that round to #777777 (4.47 : 1 on white), shipped as #767676 (4.54 : 1).
        grey = {"colorSpace": "srgb", "components": [0x77 / 255] * 3, "hex": "#767676"}
        resolved = {"permutations": [colours(fg=grey, surface__default=srgb("#ffffff"))]}
        pairs = {"contrast": {"pairs": [{"foreground": "fg", "background": "surface.default"}]}}
        report, problems = ds.contrast(resolved, pairs)
        self.assertEqual(problems, [])
        self.assertEqual(report["pairs"][0]["permutations"][0]["ratio"], 4.54)
        self.assertEqual(ds.flat({"$type": "color", "$value": grey}, None), "#767676")
        far = {**grey, "hex": "#707070"}
        problems = ds.colour_problems({"permutations": [colours(fg=far)]})
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("hex #707070 does not match the components (#777777)", problems[0])

    # required contents, own minima, name maps, brand roles, outputs

    def test_the_required_contents_are_checked(self):
        ds_dir = self.copy()
        for mode in ("light", "dark"):
            edit(ds_dir / "src" / "modes" / f"{mode}.json", lambda d: d.pop("info"))
        edit(ds_dir / "src" / "semantic.json", lambda d: (
            d.pop("border"), d["radius"]["control"].pop("$description")))
        edit(ds_dir / ds.CONFIG, lambda c: c["contrast"].update(pairs=[
            p for p in c["contrast"]["pairs"] if p["foreground"] != "info.text"]))
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(code, 0, out)  # warnings: nothing breaks without them
        findings = json.loads(out)["findings"]
        self.assertEqual({f["level"] for f in findings}, {"warning"})
        found = {(f["where"], f["message"]): f["hint"] for f in findings}
        self.assertEqual(found, {
            ("border.width", "missing: a design system should have the border width (spec/contents.md)"):
                "add the token border.width to the set semantic",
            ("info.*", "missing: a design system should have the colour of the intent info, at least "
                       "one token under info (spec/contents.md)"):
                "add a token such as info.text to the set semantic",
            ("radius.control", "has no $description (spec/contents.md)"):
                "add a $description to radius.control in the set semantic: what it is for",
        })
        modeless = {"modifiers": {}, "permutations": [{"input": {}, "tokens": {}}]}
        problems = ds.required_problems(modeless)
        self.assertEqual(len(problems), len(ds.REQUIRED) + 1)
        self.assertIn("resolver: no modifier: a design system should have at least one mode context",
                      problems[-1])
        # spec/contents.md lists exactly the names the check requires.
        contents = (ROOT / "spec" / "contents.md").read_text()
        table = contents.split("## What the check verifies", 1)[1].split("\n## ", 1)[0]
        listed = re.findall(r"`([a-z-]+(?:\.[a-z-]+|\.\*)+)`", table)
        self.assertEqual(sorted(set(listed)), sorted(name for name, _, _ in ds.REQUIRED))

    def test_a_web_design_system_keeps_its_focus_and_base_colours(self):
        ds_dir = self.copy()
        edit(ds_dir / "src" / "semantic.json", lambda d: d["focus"].pop("width"))
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(code, 1, out)
        errors = [f for f in json.loads(out)["findings"] if f["level"] == "error"]
        self.assertEqual([(f["where"], f["message"]) for f in errors], [
            ("focus.width", "missing: a design system with the css output needs the focus width, "
                            "or products lose it (spec/contents.md)")])
        # Without a web output it is advice, like the other core contents.
        edit(ds_dir / ds.CONFIG, lambda c: c.update(outputs=[o for o in c["outputs"] if o != "css"]))
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(code, 0, out)
        self.assertIn(("focus.width", "warning"), [(f["where"], f["level"]) for f in json.loads(out)["findings"]])

    def test_a_contrast_pair_may_have_an_own_minimum(self):
        grey = srgb("#767676")  # 4.54 : 1 on white
        resolved = {"permutations": [colours(fg=grey, surface__default=srgb("#ffffff"))]}
        pair = {"foreground": "fg", "background": "surface.default", "minimum": 7}
        report, problems = ds.contrast(resolved, {"contrast": {"pairs": [pair]}})
        self.assertEqual(report["pairs"][0]["minimum"], 7)
        self.assertEqual(len(problems), 1, problems)
        self.assertEqual(problems[0].message, "4.54 : 1 is below 7 : 1 (text, own minimum)")
        self.assertIn("the pair's own minimum in design-system.json", problems[0].hint)
        # Never below the level's minimum: 4 for text at AA is an error, 4 for non-text is fine.
        low = [{**pair, "minimum": 4}, {**pair, "kind": "non-text", "minimum": 4}]
        problems = ds.minimum_problems({"contrast": {"level": "AA", "pairs": low}})
        self.assertEqual([(p.where, p.message) for p in problems],
                         [("design-system.json#/contrast/pairs/0/minimum",
                           "4 : 1 is below the AA minimum 4.5 : 1 (text)")])
        ds_dir = self.copy()
        edit(ds_dir / ds.CONFIG, lambda c: c["contrast"]["pairs"][0].update(minimum=7))
        edit(ds_dir / ds.CONFIG, lambda c: c["contrast"]["pairs"][2].update(minimum=7))
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(code, 1)
        errors = [f["where"] for f in json.loads(out)["findings"] if f["level"] == "error"]
        self.assertTrue(errors, out)
        self.assertTrue(all(w.startswith("content.muted on surface.default") for w in errors), errors)
        edit(ds_dir / ds.CONFIG, lambda c: c["contrast"]["pairs"][0].update(minimum=3))
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(json.loads(out)["findings"][0]["where"],
                         "design-system.json#/contrast/pairs/0/minimum")
        schema = json.loads((ROOT / "schemas" / "v1" / "config.schema.json").read_text())
        config = json.loads((FIXTURE / ds.CONFIG).read_text())
        config["contrast"]["pairs"][0]["minimum"] = 22
        self.assertTrue(list(ds.Draft202012Validator(schema).iter_errors(config)))

    def test_build_since_takes_a_name_map_for_a_first_migration(self):
        ds_dir = self.copy()
        edit(ds_dir / "src" / "semantic.json", lambda d: d["radius"].update(
            overlay=d["radius"].pop("panel")))
        names = ds_dir.parent / f"{ds_dir.name}-names.json"
        names.write_text(json.dumps({"radius.panel": "radius.overlay",
                                     "--card-radius": "radius.overlay"}))
        out = ds_dir / "next"
        # A first migration: no previous release, the map alone asks for migration notes (a
        # warning).
        code, data, _ = run("build", ds_dir, "--out", out, "--since", names, "--json")
        self.assertEqual(code, 0, data)
        self.assertEqual([(f["level"], f["message"]) for f in json.loads(data)["findings"]],
                         [("warning", "the entry of 1.0.0 has no migration notes for the name map")])
        changelog = ds_dir / "CHANGELOG.md"
        changelog.write_text(changelog.read_text() + "\n### Migration\n\n"
                             "- `radius.panel` → `radius.overlay`.\n- `--card-radius`: see above.\n")
        code, data, _ = run("build", ds_dir, "--out", out, "--since", names, "--json")
        self.assertEqual([(f["where"], f["message"]) for f in json.loads(data)["findings"]],
                         [("CHANGELOG.md", "the section Migration of 1.0.0 does not name "
                           "--card-radius with radius.overlay on one line")])
        changelog.write_text(changelog.read_text().replace(
            "- `--card-radius`: see above.", "- `--card-radius` becomes `--ds-radius-overlay` "
            "(radius.overlay)."))
        code, _, err = run("build", ds_dir, "--out", out, "--since", names)
        self.assertEqual(code, 0, err)
        self.assertNotIn("warning:", err)
        # A name with no token any more maps to null; the section Migration names it with why.
        names.write_text(json.dumps({"radius.panel": "radius.overlay", "--card-radius": "radius.overlay",
                                     "--status-open": None}))
        code, data, _ = run("build", ds_dir, "--out", out, "--since", names, "--json")
        self.assertEqual(code, 0, data)
        self.assertEqual([f["message"] for f in json.loads(data)["findings"]],
                         ["the section Migration of 1.0.0 does not name --status-open"])
        changelog.write_text(changelog.read_text() + "- `--status-open`: moved to the product.\n")
        code, _, err = run("build", ds_dir, "--out", out, "--since", names)
        self.assertEqual(code, 0, err)
        self.assertNotIn("warning:", err)
        names.write_text(json.dumps({"radius.panel": "radius.overlay", "--card-radius": "radius.overlay"}))
        # With the previous release: renamed, not removed, but still only in a major version.
        code, data, _ = run("build", ds_dir, "--out", out, "--since", self.dist, "--since", names,
                            "--json")
        self.assertEqual(code, 1)
        self.assertEqual([(f["where"], f["message"]) for f in json.loads(data)["findings"]],
                         [("radius.panel", "renamed to radius.overlay since 1.0.0 without a "
                           "major version")])
        (ds_dir / "VERSION").write_text("2.0.0\n")
        changelog.write_text(changelog.read_text().replace("## [1.0.0] - 2026-01-15", "## [2.0.0]"))
        code, _, err = run("build", ds_dir, "--out", out, "--since", self.dist, "--since", names)
        self.assertEqual(code, 0, err)
        # A map to a token the release does not have, and usage errors.
        names.write_text(json.dumps({"radius.panel": "radius.panel"}))
        code, data, _ = run("build", ds_dir, "--out", out, "--since", names, "--json")
        self.assertIn(("--since: radius.panel", "is mapped to radius.panel, which this release "
                       "does not have"),
                      [(f["where"], f["message"]) for f in json.loads(data)["findings"]])
        for bad in ([], {"old name": "radius.overlay"}, {"radius.panel": 1}):
            names.write_text(json.dumps(bad))
            self.assertEqual(run("build", ds_dir, "--out", out, "--since", names)[0], 2, bad)
        names.write_text(json.dumps({"radius.panel": "radius.overlay"}))
        self.assertEqual(run("build", ds_dir, "--out", out, "--since", names, "--since",
                             names)[0], 2, "one name map at most")

    def test_a_design_system_reads_own_brand_roles(self):
        # The brand release has an own role x-loyalty per context (brand-base, decision 0027 of
        # the project handbook); x-loyalty.text reads it like any brand role.
        brand = json.loads((FIXTURE / "external" / "brand" / "tokens" / "tokens.json").read_text())
        self.assertIn("x-loyalty", brand["color"]["role"]["dark"])
        tokens = json.loads(self.read("json/tokens.json"))
        for permutation in tokens["permutations"]:
            self.assertEqual(permutation["tokens"]["x-loyalty.text"]["$value"]["hex"],
                             "#7c3aed" if permutation["input"]["colorScheme"] == "light"
                             else "#c4b5fd")
            self.assertFalse([i for i in permutation["tokens"] if i.startswith("color.")],
                             "brand roles stay primitive")
        self.assertEqual(ds.name_problems("x-loyalty.text", VOCABULARY), [])

    def test_only_the_outputs_of_this_base_are_configured(self):
        schema = json.loads((ROOT / "schemas" / "v1" / "config.schema.json").read_text())
        outputs = schema["properties"]["outputs"]
        # The schema offers exactly the outputs the pipeline builds, and the fixture's build
        # (with every output) wrote the file of each.
        self.assertEqual(outputs["items"]["enum"], list(ds.OUTPUTS))
        self.assertEqual(json.loads((FIXTURE / ds.CONFIG).read_text())["outputs"], list(ds.OUTPUTS))
        for output, file in ds.OUTPUTS.items():
            self.assertTrue((self.dist / file).is_file(), output)
        self.assertLessEqual(set(outputs["allOf"][1]["contains"]["enum"]), set(ds.OUTPUTS))
        table = (ROOT / "spec" / "outputs.md").read_text().split("## Configuration")[0]
        for file in ds.OUTPUTS.values():
            self.assertIn(f"`{file}`", table)
        for name in ("react", "tailwind", "shadcn", "swift", "compose", "android", "flutter",
                     "icons"):
            with self.subTest(name):
                config = json.loads((FIXTURE / ds.CONFIG).read_text())
                config["outputs"].append(name)
                errors = list(ds.Draft202012Validator(schema).iter_errors(config))
                self.assertEqual([e.validator for e in errors], ["enum"], f"{name} is no output")
                self.assertNotIn(f"`{name}", table.lower())
        ds_dir = self.copy()
        edit(ds_dir / ds.CONFIG, lambda d: d.update(outputs=["json", "contrast", "tailwind"]))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("error: design-system.json#/outputs/2: 'tailwind' is not one of", err)
        self.assertIn("from the outputs this pipeline builds: json, contrast, css, ts, catalog", err)

    def test_the_build_writes_only_the_configured_outputs(self):
        ds_dir = self.copy()
        edit(ds_dir / ds.CONFIG, lambda d: d.update(outputs=["json", "contrast", "ts"]))
        out = Path(self.tmp.name) / "only-ts"
        code, _, err = run("build", ds_dir, "--out", out)
        self.assertEqual(code, 0, err)
        written = {o for o, file in ds.OUTPUTS.items() if (out / file).is_file()}
        self.assertEqual(written, {"json", "contrast", "ts"})

    # platforms

    def test_files_are_written_with_lf_and_programs_found_on_path(self):
        import ast
        for path in (ROOT / "tools" / "ds.py", ROOT / "scripts" / "build"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in (
                        "write_text", "open"):
                    keywords = {k.arg for k in node.keywords}
                    reading = (node.args and isinstance(node.args[0], ast.Constant)
                               and node.args[0].value in ("r", "rb"))
                    if not reading:
                        self.assertIn("newline", keywords, f"{path.name}:{node.lineno}")
                if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "run":
                    self.assertIsInstance(node.args[0], ast.List, f"{path.name}:{node.lineno}")
                    self.assertIsInstance(node.args[0].elts[0], ast.Name,
                                          f"{path.name}:{node.lineno}: a program from shutil.which")

    def test_terrazzo_reads_file_urls(self):
        workdir = Path(self.tmp.name) / "urls"
        ds.resolve(FIXTURE, json.loads((FIXTURE / ds.CONFIG).read_text()),
                   ROOT / "node_modules", workdir)
        config = (workdir / "resolve" / "terrazzo.config.mjs").read_text()
        resolver = (FIXTURE / "src" / "example.resolver.json").as_uri()
        self.assertIn(f'tokens: ["{resolver}"]', config)
        self.assertIn(f'outDir: "{(workdir / "resolve" / "out").as_uri()}/"', config)

    def test_paths_in_findings_are_relative_to_the_target(self):
        ds_dir = self.copy()
        self.assertEqual(run("build", ds_dir)[0], 0)
        (ds_dir / "dist" / "css" / "tokens.css").write_text("/* edited */\n")
        code, out, err = run("build", ds_dir, "--check", "--json")
        self.assertEqual(code, 1, err)
        self.assertIn(("dist/css/tokens.css", "differs from a fresh build"),
                      [(f["where"], f["message"]) for f in json.loads(out)["findings"]])
        code, _, err = run("build", ds_dir, "--check")
        self.assertIn("dist/css/tokens.css: differs from a fresh build", err)
        self.assertNotIn(str(ds_dir), err)

    def test_the_output_is_utf8_whatever_the_console(self):
        ds_dir = self.copy()
        (ds_dir / "VERSION").write_text("1١.0.0\n")  # a non-ASCII digit in the finding
        ascii_console = {**os.environ, "PYTHONIOENCODING": "ascii"}
        for json_mode in ([], ["--json"]):
            checked = subprocess.run([sys.executable, ROOT / "tools" / "ds.py", "check", ds_dir,
                                      *json_mode], capture_output=True, env=ascii_console)
            self.assertEqual(checked.returncode, 1, checked.stderr)
            self.assertIn("1١.0.0", (checked.stdout + checked.stderr).decode("utf-8"))

    def test_every_command_has_help(self):
        parser = ds.parser_for()
        commands = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        self.assertEqual(sorted(commands.choices), sorted(ds.COMMANDS))
        for name, sub in commands.choices.items():
            self.assertTrue(sub.description, name)
            self.assertTrue(all(a.help for a in sub._actions), name)
        self.assertEqual({a.dest: bool(a.help) for a in commands._choices_actions},
                         dict.fromkeys(ds.COMMANDS, True))


if __name__ == "__main__":
    unittest.main()
