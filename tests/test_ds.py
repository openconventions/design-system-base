"""Tests of tools/ds.py against the fictional Example Co design system in tests/fixtures/."""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "example-co"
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
        self.assertIn("4 permutation(s), 13 contrast pair(s): ok", out)

    def test_name_lint_reports_excluded_names_and_unknown_roles(self):
        ds_dir = self.copy()
        semantic = ds_dir / "src" / "semantic.json"
        colour = {"$type": "color", "$value": "{color.gray.50}"}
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
        misses = [line for line in err.splitlines() if line.startswith("contrast:")]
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
                "surface.x-glass.hover", "surface.x-glass.x-frosted.hover"]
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
        self.assertEqual(ds.rgba({**oklch, "hex": "#33aa99"})[0][0], 0.2)
        shadow = {"$type": "shadow", "$value": {"color": oklch}}
        problems = ds.colour_problems({"permutations": [{"input": {}, "tokens": {
            "shadow.raised": shadow, "x-glow.default": {"$type": "color", "$value": oklch},
        }}]})
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("colour: shadow.raised [default]: colour space 'oklch' without", problems[0])
        ds_dir = self.copy()
        edit(ds_dir / "src" / "modes" / "dark.json", lambda d: d.update(
            {"x-glow": {"$type": "color", "default": {"$value": oklch}}}))
        edit(ds_dir / "src" / "modes" / "light.json", lambda d: d.update(
            {"x-glow": {"$type": "color", "default": {"$value": {**oklch, "hex": "#33aa99"}}}}))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1, "an oklch colour without hex outside contrast pairs fails")
        self.assertIn("colour: x-glow.default [colorScheme=dark, contrast=standard]", err)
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
        edit(night / "tokens" / "tokens.json", lambda d: d["color"]["palette"].pop("night"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("tokens/tokens.json: content differs from the manifest", err)

    def test_the_brand_release_must_have_the_fields_the_pipeline_uses(self):
        ds_dir = self.copy()
        brand = ds_dir / "external" / "brand"
        rerelease(brand, lambda m: (m.pop("brand"), m.pop("fonts")))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("manifest.json: no brand with slug and name", err)
        rerelease(brand, lambda m: m.update(brand={"slug": "example", "name": "Example Co",
                                                   "cssPrefix": "ex"}))
        code, _, err = run("check", ds_dir)
        self.assertIn("ships fonts/woff2/example-sans-bold.woff2 but manifest.json has no fonts", err)
        (brand / "fonts" / "fonts.css").write_text("/* changed */\n")
        code, _, err = run("check", ds_dir)
        self.assertIn("fonts/fonts.css: content differs from the manifest", err)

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

    # outputs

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
        self.assertIn("content.muted", varying)
        self.assertNotIn("space.4", varying)

    def test_css_structure(self):
        resolved = json.loads(self.read("json/tokens.json"))
        entries, varying = ds.css_entries(resolved)
        rules = css_rules(self.read("css/tokens.css"))
        self.assertEqual(len(rules), len(entries))
        for (media, selector, declarations), entry in zip(rules, entries):
            self.assertEqual(media, " and ".join(entry["media"]) or None)
            self.assertEqual(selector, f":where({', '.join(entry['selectors'])})")
            self.assertEqual(declarations.get("color-scheme"), entry["input"]["colorScheme"])
            names = {n for n in declarations if n.startswith("--ds-")}
            wanted = entry["include"]
            wanted = resolved["permutations"][0]["tokens"] if wanted is None else wanted
            expected = {"--ds-" + i.replace(".", "-") for i in wanted}
            self.assertLessEqual(expected, names)  # typography adds -font-size and the like
            self.assertTrue(all(any(n == e or n.startswith(e + "-") for e in expected) for n in names))
        dark = next(r for r in rules if r[0] == "(prefers-color-scheme: dark)")
        self.assertIn(":not([data-theme]):not([data-theme] *)", dark[1])
        attribute = next(r for r in rules if r[0] is None and '[data-theme="dark"]' in r[1]
                         and '[data-contrast="high"]' not in r[1])
        self.assertEqual(dark[2], attribute[2], "attribute and system setting give the same values")
        self.assertNotEqual(dark[2]["--ds-surface-default"], rules[0][2]["--ds-surface-default"])

    def test_color_scheme_only_for_light_and_dark(self):
        colour = {"$type": "color", "$value": srgb("#ffffff")}
        resolved = {
            "modifiers": {"colorScheme": {"contexts": ["light", "dark", "x-sepia"], "default": "light"}},
            "permutations": [{"input": {"colorScheme": c}, "tokens": {"surface.default": colour}}
                             for c in ("light", "dark", "x-sepia")],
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
        page = ds.build_catalog({"name": "example-co/design-system"}, "1.0.0", resolved,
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
        page = ds.build_catalog({"name": "example-co/design-system"}, "1.0.0", resolved,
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
        out = Path(self.tmp.name) / "locked-release"
        locked = out / "locked"
        locked.mkdir(parents=True)
        (out / "manifest.json").write_text('{"name": "example-co/design-system"}\n')
        (locked / "file").write_text("kept\n")
        locked.chmod(0o500)
        try:
            code, _, err = run("build", FIXTURE, "--out", out)
        finally:
            locked.chmod(0o700)
        self.assertEqual(code, 1)
        self.assertIn(f"build: cannot replace {out}", err)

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
        edit(consumer / ds.CONFIG, lambda d: d.update(prefix={"css": "ex"}))
        built = self.run_vendored(base, "build", consumer, "--out", consumer / "dist")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIn("--ex-content-default:", (consumer / "dist" / "css" / "tokens.css").read_text())
        self.assertEqual(ds.oc_release.verify(base), [])
        self.assertEqual(ds.oc_release.verify(consumer / "dist"), [])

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
        self.assertIn("package-lock.json differs from the base's package-lock.json", checked.stderr)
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
        self.assertEqual((tools / "args").read_text(), "ci --ignore-scripts --no-audit --no-fund")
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
        self.assertEqual(code, 1)
        self.assertIn("content.on-x-loyalty: the own name 'x-loyalty' is not listed with a reason "
                      "in extensions.md", err)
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
        self.assertIn("systemSettings: colorScheme=dark: only an own modifier or an own context", err)
        self.assertIn("systemSettings: x-transparency=full: the default context needs no", err)
        self.assertIn("systemSettings: motion=reduced: no such modifier context", err)
        # No media feature switches two contexts: neither a fixed nor another own one.
        self.assertIn("systemSettings: contrast=x-dim: (prefers-color-scheme: dark) already "
                      "switches colorScheme=dark", err)
        self.assertIn("systemSettings: contrast=x-less: (prefers-reduced-transparency: "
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
        self.assertIn("design-system.json: licence: 'MIT OR Apache-2.0' does not match", err)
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
            "names no licence of the brand": {**manifest, "licence": None},
            "has no copyright of the brand": {**manifest, "copyright": " "},
            "no licence text LICENSES/LicenseRef-Example-Co-Brand.txt": {**manifest, "files": files},
            "Example Sans: a shipped font needs its copyright": {**manifest, "fonts": fonts},
        }
        for expected, case in cases.items():
            with self.subTest(expected):
                self.assertIn(expected, "\n".join(ds.font_problems(case)))
        # A brand without shipped fonts gives nothing to the release and needs neither.
        bare = {**manifest, "fonts": [f for f in manifest["fonts"] if f.get("redistribute") is False],
                "files": {k: v for k, v in manifest["files"].items() if not k.startswith("fonts/")}}
        bare.pop("licence"), bare.pop("copyright")
        self.assertEqual(ds.font_problems(bare), [])
        ds_dir = self.copy()
        rerelease(ds_dir / "external" / "brand", lambda m: m.pop("copyright"))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1)
        self.assertIn("ships fonts but has no copyright of the brand", err)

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
        self.assertIn("design-system.json: copyright:", err)
        edit(ds_dir / ds.CONFIG, lambda d: d.update(copyright="2026 Example Co"))
        rerelease(ds_dir / "external" / "brand", lambda m: m.update(copyright=[]))
        code, _, err = run("check", ds_dir)
        self.assertIn("ships fonts but has no copyright of the brand", err)

    def test_the_base_release_carries_its_licences(self):
        _, base = self.vendored()
        for licence in ("Apache-2.0", "CC-BY-4.0"):
            self.assertEqual((base / "LICENSES" / f"{licence}.txt").read_bytes(),
                             (ROOT / "LICENSES" / f"{licence}.txt").read_bytes())
        self.assertIn('path = "vocabulary/**"', (base / "REUSE.toml").read_text())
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
        edit(design / ds.CONFIG, lambda d: d.update(profile="embedded", brand="../dist/brand/"))
        edit(design / "src" / "example.resolver.json", lambda r: r["sets"]["brand"].update(
            sources=[{"$ref": "../../dist/brand/tokens/tokens.json"}]))
        return product, design

    def test_the_embedded_profile_builds_into_dist_design_system(self):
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
        self.assertIn(f"no licence text {product / 'LICENSES'}", err)
        other = product.parent / f"{product.name}-tokens"
        shutil.copytree(design, other)
        code, _, err = run("check", other)
        self.assertEqual(code, 1)
        self.assertIn("an embedded design system lives in design/ of its product", err)

    def test_a_separate_design_system_builds_into_its_dist_by_default(self):
        ds_dir = self.copy()
        code, out, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn(f"build: {ds_dir / 'dist'}:", out)


if __name__ == "__main__":
    unittest.main()
