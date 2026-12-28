"""Tests of the adoption layer of tools/ds.py: `init`, `--json` findings and the exit codes."""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from test_ds import FIXTURE, ROOT, ds, edit, rerelease, reuse_lint, run

sys.path.insert(0, str(ROOT / "scripts"))
import validate_examples  # noqa: E402

# The findings format of common (vendored in external/common/schemas/v1/), resolved by its $id
# through the offline registry of validate_examples.
FINDINGS_ID = "https://openconventions.github.io/common/schemas/v1/findings.schema.json"
FINDINGS = Draft202012Validator({"$ref": FINDINGS_ID}, registry=validate_examples.load_schemas()[1])
LICENCE = ["--licence", "LicenseRef-Example-Co", "--copyright", "2026 Example Co"]


def findings(*args):
    """Runs ds.main with --json; returns (exit code, the one JSON object on stdout)."""
    code, out, err = run(*args, "--json")
    try:
        data = json.loads(out)
    except ValueError as error:
        raise AssertionError(f"stdout is not one JSON object ({error}): {out!r} {err!r}")
    errors = sorted(e.message for e in FINDINGS.iter_errors(data))
    assert not errors, errors
    assert data["ok"] == (code == 0), (code, data)
    assert data["ok"] == (not any(f["level"] == "error" for f in data["findings"])), data
    return code, data


def errors_of(data):
    return [f for f in data["findings"] if f["level"] == "error"]


class Adoption(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def separate(self, name="ds"):
        """A new repository with the Example Co brand release vendored in external/brand/."""
        ds_dir = self.root / name
        shutil.copytree(FIXTURE / "external" / "brand", ds_dir / "external" / "brand")
        return ds_dir

    def initialised(self, *options):
        ds_dir = self.separate()
        code, _, err = run("init", ds_dir, *options, *LICENCE)
        self.assertEqual(code, 0, err)
        return ds_dir

    # init

    def test_placeholder_licence_texts(self):
        # A LicenseRef-… has no text on spdx.org: its placeholder asks for the terms instead.
        ds_dir = self.initialised()
        text = (ds_dir / "LICENSES" / "LicenseRef-Example-Co.txt").read_text()
        self.assertIn(ds.PLACEHOLDER, text)
        self.assertNotIn("spdx.org", text)
        self.assertIn("https://spdx.org/licenses/MIT.html", ds.licence_placeholder("MIT"))
        # A licence text that is already there is kept and is no placeholder, for init and for check.
        kept = self.separate("kept")
        (kept / "LICENSES").mkdir()
        (kept / "LICENSES" / "LicenseRef-Example-Co.txt").write_text("All rights reserved.\n")
        code, out, err = run("init", kept, *LICENCE, "--force")
        self.assertEqual(code, 0, err)
        self.assertNotIn("placeholder", err)
        self.assertEqual((kept / "LICENSES" / "LicenseRef-Example-Co.txt").read_text(), "All rights reserved.\n")
        code, data = findings("check", kept)
        self.assertEqual(code, 0, data)
        self.assertFalse([f for f in data["findings"] if "placeholder" in f["message"]], data)

    def test_init_takes_the_names_of_the_fallback_fonts_out_of_their_quotes(self):
        def family(fallback):
            fonts = [{"family": "Example Sans", "fallback": fallback}]
            return ds.starter_tokens({"fonts": fonts})["font"]["body"]["$value"]

        self.assertEqual(family("\"Segoe UI\", 'Noto, Sans' , system-ui, sans-serif"),
                         ["Example Sans", "Segoe UI", "Noto, Sans", "system-ui", "sans-serif"])
        self.assertEqual(family(""), ["Example Sans", "system-ui", "sans-serif"])

    def test_init_writes_a_design_system_that_checks_and_builds(self):
        ds_dir = self.separate()
        code, out, err = run("init", ds_dir, "--dark", *LICENCE)
        self.assertEqual(code, 0, err)
        self.assertIn("wrote 16 file(s)", out)
        self.assertNotIn("light only", err)
        script = ds_dir / "scripts" / "release"
        self.assertTrue(os.access(script, os.X_OK))
        self.assertIn("design-system-base/tools/oc_publish.py . --title 'Example Co design system'",
                      script.read_text())
        self.assertIn("note: LICENSES/LicenseRef-Example-Co.txt: is a placeholder", err)
        config = json.loads((ds_dir / ds.CONFIG).read_text())
        self.assertEqual({k: config[k] for k in ("release", "name", "placement", "brand", "resolver")},
                         {"release": "example-co/design-system", "name": "Example Co design system",
                          "placement": "separate", "brand": "external/brand/",
                          "resolver": "src/example.resolver.json"})
        self.assertEqual(config["outputs"], ["json", "contrast", "css"])
        self.assertEqual((ds_dir / "VERSION").read_text(), "0.1.0\n")
        resolver = json.loads((ds_dir / "src" / "example.resolver.json").read_text())
        self.assertEqual(list(resolver["sets"]), ["brand", "primitive", "semantic"])
        self.assertEqual(resolver["modifiers"]["colorScheme"]["contexts"],
                         {"light": [], "dark": [{"$ref": "modes/dark.tokens.json"}]})
        self.assertEqual(resolver["sets"]["semantic"], {"sources": [{"$ref": "semantic.tokens.json"}]})
        self.assertIn("## [0.1.0]\n", (ds_dir / "CHANGELOG.md").read_text())
        self.assertEqual((ds_dir / ".gitattributes").read_text(), ds.oc_tools.GITATTRIBUTES)
        agents = (ds_dir / "AGENTS.md").read_text()
        self.assertIn("## Commands\n", agents)
        self.assertIn("`python3 external/design-system-base/tools/ds.py check .`", agents)
        self.assertIn("tools/ds.py build . --since <previous dist>`", agents)
        written = [p for p in ds_dir.rglob("*") if p.is_file() and "external" not in p.parts]
        self.assertEqual([p.name for p in written if b"\r" in p.read_bytes()], [])
        self.assertIn(".ds-tools/", (ds_dir / ".gitignore").read_text().splitlines())
        reuse = (ds_dir / "REUSE.toml").read_text()
        self.assertIn('path = "**"\nprecedence = "closest"\n', reuse)
        self.assertIn(ds.PLACEHOLDER, (ds_dir / "LICENSES" / "LicenseRef-Example-Co.txt").read_text())
        for text in ("LicenseRef-Example-Co-Brand.txt", "LicenseRef-Example-Font.txt"):
            self.assertTrue((ds_dir / "LICENSES" / text).is_file(), "the brand's licence texts")
        self.assertEqual(ds.read_extensions(ds_dir), ({}, []))
        code, data = findings("check", ds_dir)
        self.assertEqual(code, 0, data)
        self.assertEqual([(f["level"], f["where"]) for f in data["findings"]],
                         [("warning", "LICENSES/LicenseRef-Example-Co.txt")])
        code, out, err = run("check", ds_dir)
        self.assertIn("2 permutation(s), 10 contrast pair(s): ok", out)
        self.assertIn("warning: LICENSES/LicenseRef-Example-Co.txt: still holds the placeholder", err)
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertEqual(ds.oc_release.verify(ds_dir / "dist"), [])
        code, data = findings("build", ds_dir, "--check")
        self.assertEqual(code, 0, data)
        self.assertTrue((ds_dir / "dist" / "css" / "tokens.css").is_file())
        self.assertEqual(reuse_lint(ds_dir), "")

    def test_init_writes_the_required_contents(self):
        ds_dir = self.initialised("--dark")
        tokens = json.loads((ds_dir / "src" / "semantic.tokens.json").read_text())
        ids = {f"{group}.{name}" for group, names in tokens.items() for name in names
               if not name.startswith("$")}
        for name, _, _ in ds.REQUIRED:
            if name.endswith(".*"):
                self.assertTrue(any(i.startswith(name[:-1]) for i in ids), name)
            else:
                self.assertIn(name, ids)
        self.assertEqual(tokens["font"]["body"]["$value"], ["Example Sans", "system-ui", "sans-serif"])
        primitive = json.loads((ds_dir / "src" / "primitive.tokens.json").read_text())
        self.assertIn(ds.STARTER, primitive["color"]["danger"]["dark"]["$description"])
        dark = json.loads((ds_dir / "src" / "modes" / "dark.tokens.json").read_text())
        self.assertEqual(dark["danger"]["text"]["$value"], "{color.danger.dark}")
        # A starter text colour reaches 4.5 : 1 on any background, black or white at the latest.
        for background in ("#ffffff", "#000000", "#767676", "#777777", "#0b1120", "#fff8e1",
                           "#5b5b5b"):
            rgb = [int(background[i : i + 2], 16) / 255 for i in (1, 3, 5)]
            for hue in ds.INIT_HUES.values():
                self.assertGreaterEqual(ds.ratio(ds.starter_text(hue, rgb), rgb), 4.5,
                                        (background, hue))

    def test_init_follows_vendoring(self):
        ds_dir = self.separate()
        for name in ("vendir.yml", "vendir.lock.yml"):
            (ds_dir / name).write_text("directories: []\n")
        (ds_dir / ".git").mkdir()
        code, _, err = run("init", ds_dir, *LICENCE)
        self.assertEqual(code, 0, err)

    def test_init_an_embedded_design_system(self):
        product = self.root / "product"
        shutil.copytree(FIXTURE / "external" / "brand", product / "dist" / "brand")
        design = product / "design"
        (design / "brand").mkdir(parents=True)  # the embedded brand's sources stay
        (design / "VERSION").write_text("2.0.0\n")  # shared with the embedded brand: kept
        code, out, err = run("init", design, "--embedded", "--release", "example-co/shop",
                             "--name", "Example Shop design system", *LICENCE)
        self.assertEqual(code, 0, err)
        self.assertEqual((design / "VERSION").read_text(), "2.0.0\n")
        config = json.loads((design / ds.CONFIG).read_text())
        self.assertEqual((config["placement"], config["brand"], config["resolver"], config["release"]),
                         ("embedded", "../dist/brand/", "example.resolver.json", "example-co/shop"))
        self.assertTrue((design / "semantic.tokens.json").is_file())
        self.assertIn("## [2.0.0]\n", (design / "CHANGELOG.md").read_text(), "the shared VERSION")
        self.assertIn("ds.py build design` – builds the release into `dist/design-system/`",
                      (product / "AGENTS.md").read_text())
        self.assertTrue((product / ".gitattributes").is_file())
        self.assertFalse((product / "scripts").exists(), "released with its product")
        self.assertTrue((product / "LICENSES" / "LicenseRef-Example-Co.txt").is_file())
        self.assertFalse((design / "LICENSES").exists())
        reuse = (design / "REUSE.toml").read_text()
        self.assertIn('"semantic.tokens.json"', reuse)
        self.assertNotIn('"**"', reuse, "the embedded brand in design/brand/ keeps its own rights")
        code, out, err = run("build", design)
        self.assertEqual(code, 0, err)
        manifest = json.loads((product / "dist" / "design-system" / "manifest.json").read_text())
        self.assertEqual((manifest["name"], manifest["version"]), ("example-co/shop", "2.0.0"))
        self.assertEqual(run("build", design, "--check")[0], 0)
        code, data = findings("init", product, "--embedded", *LICENCE)
        self.assertEqual(code, 2, "an embedded design system lives in design/")
        self.assertIn(str(design), data["findings"][0]["message"])

    def test_init_is_light_only_and_says_so_where_the_brand_has_a_dark_context(self):
        ds_dir = self.separate()
        code, data = findings("init", ds_dir, *LICENCE)
        self.assertEqual(code, 0, data)
        [found] = [f for f in data["findings"] if f["level"] == "warning"]
        self.assertIn("light only, although the brand has a dark context", found["message"])
        self.assertIn("--dark", found["hint"])
        resolver = json.loads((ds_dir / "src" / "example.resolver.json").read_text())
        self.assertEqual(resolver["modifiers"]["colorScheme"]["contexts"], {"light": []})
        primitive = json.loads((ds_dir / "src" / "primitive.tokens.json").read_text())
        self.assertNotIn("dark", primitive["color"]["danger"])
        self.assertEqual(run("build", ds_dir)[0], 0)
        self.assertNotIn("dark", (ds_dir / "dist" / "css" / "tokens.css").read_text())

    def test_init_without_a_dark_brand_context_has_light_only(self):
        ds_dir = self.separate()
        brand = ds_dir / "external" / "brand"
        tokens = brand / "tokens" / "tokens.json"
        edit(tokens, lambda t: (t["color"]["context"].pop("dark"), t["color"]["role"].pop("dark")))
        rerelease(brand, lambda m: None)
        code, data = findings("init", ds_dir, "--dark", *LICENCE)
        self.assertEqual(code, 1)
        self.assertIn("the brand has no dark context to read", data["findings"][0]["message"])
        code, _, err = run("init", ds_dir, *LICENCE)
        self.assertEqual(code, 0, err)
        self.assertNotIn("light only", err)
        resolver = json.loads((ds_dir / "src" / "example.resolver.json").read_text())
        self.assertEqual(resolver["modifiers"]["colorScheme"]["contexts"], {"light": []})
        self.assertFalse((ds_dir / "src" / "modes").exists())
        code, out, err = run("check", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertIn("1 permutation(s)", out)
        self.assertEqual(run("build", ds_dir)[0], 0)

    def test_init_copies_a_known_licence_text_and_never_overwrites(self):
        ds_dir = self.separate()
        apache = ["--licence", "Apache-2.0", "--copyright", "2026 Example Co"]
        code, data = findings("init", ds_dir, *apache)
        self.assertEqual(code, 0, data)
        self.assertEqual((ds_dir / "LICENSES" / "Apache-2.0.txt").read_bytes(),
                         (ROOT / "LICENSES" / "Apache-2.0.txt").read_bytes())
        self.assertEqual(json.loads((ds_dir / ds.CONFIG).read_text())["copyright"],
                         "2026 Example Co")
        semantic = ds_dir / "src" / "semantic.tokens.json"
        semantic.write_text("{}\n")
        (ds_dir / "VERSION").unlink()
        code, data = findings("init", ds_dir, *apache)
        self.assertEqual(code, 1)
        self.assertIn("is not empty", errors_of(data)[0]["message"])
        self.assertIn("--force", errors_of(data)[0]["hint"])
        code, out, err = run("init", ds_dir, *apache, "--force")
        self.assertEqual(code, 0, err)
        self.assertIn("wrote 1 file(s), kept", out)
        self.assertEqual(semantic.read_text(), "{}\n", "an existing file is kept")
        self.assertEqual((ds_dir / "VERSION").read_text(), "0.1.0\n", "a missing file is added")
        # An existing .gitignore gets the line once.
        other = self.separate("other")
        (other / ".gitignore").write_text("node_modules/")
        self.assertEqual(run("init", other, "--licence", "MIT", "--copyright", "2026 Example Co",
                             "--force")[0], 0)
        self.assertEqual((other / ".gitignore").read_text(), "node_modules/\n.ds-tools/\n")
        self.assertIn("reuse download MIT", (other / "LICENSES" / "MIT.txt").read_text())
        # An existing AGENTS.md gets the section Commands once; one with its own section a note.
        agents = self.separate("agents") / "AGENTS.md"
        agents.write_text("# AGENTS.md – agents\n\nRead `.agents/handbook.md` first.")
        self.assertEqual(run("init", agents.parent, *LICENCE, "--force")[0], 0)
        text = agents.read_text()
        self.assertTrue(text.startswith("# AGENTS.md – agents\n\nRead `.agents/handbook.md` first.\n\n"
                                        "## Commands\n"), text)
        self.assertEqual(run("init", agents.parent, *LICENCE, "--force")[0], 0)
        self.assertEqual(agents.read_text(), text, "appended once")
        commands = self.separate("commands") / "AGENTS.md"
        commands.write_text("# AGENTS.md\n\n## Commands\n\n- `make` – builds everything.\n")
        code, data = findings("init", commands.parent, *LICENCE, "--force")
        self.assertEqual(code, 0, data)
        self.assertIn(("note", "AGENTS.md"), [(f["level"], f["where"]) for f in data["findings"]])
        self.assertNotIn("ds.py", commands.read_text())

    def test_init_usage_errors(self):
        ds_dir = self.root / "empty"
        code, data = findings("init", ds_dir, *LICENCE)
        self.assertEqual(code, 2, "no brand release to build on")
        self.assertIn("external/brand/", errors_of(data)[0]["hint"])
        self.assertFalse(ds_dir.exists(), "nothing is written")
        code, data = findings("init", self.separate(), "--copyright", "2026 Example Co")
        self.assertEqual(code, 2, "--licence is required")
        self.assertIn("--licence", errors_of(data)[0]["message"])
        code, data = findings("init", self.separate("holder"), "--licence", "MIT")
        self.assertEqual(code, 2, "--copyright is required: the holder is the owner's fact")
        self.assertIn("--copyright", errors_of(data)[0]["message"])
        self.assertFalse((self.root / "holder" / ds.CONFIG).exists())
        code, data = findings("init", self.separate("bad"), "--licence", "MIT OR Apache-2.0",
                              "--copyright", "2026 Example Co")
        self.assertEqual(code, 2)
        code, data = findings("init", self.separate("blank"), "--licence", "MIT",
                              "--copyright", " ")
        self.assertEqual(code, 2, "a blank copyright")
        code, _, err = run("init", self.separate("text"))
        self.assertEqual(code, 2, "argparse's usage error in the text output")
        self.assertEqual(err, "error: ds.py init: the following arguments are required: --licence, "
                              "--copyright\n  hint: run `ds.py init --help`\n")
        code, data = findings("init", self.separate("json"))
        self.assertEqual([(f["where"], f["hint"]) for f in data["findings"]],
                         [("ds.py init", "run `ds.py init --help`")])
        code, data = findings("init", self.separate("old"), "--name", "example-co/shop", *LICENCE)
        self.assertEqual(code, 2, "--name is the display name")
        self.assertIn("--release example-co/shop", errors_of(data)[0]["message"])
        code, data = findings("bogus")
        self.assertEqual((code, data["findings"][0]["where"]), (2, "ds.py"))
        brand = self.separate("broken") / "external" / "brand"
        (brand / "RIGHTS.md").write_text("edited\n")
        code, data = findings("init", brand.parent.parent, *LICENCE)
        self.assertEqual(code, 1)
        self.assertIn("vendor the brand release again", errors_of(data)[0]["hint"])

    # findings and exit codes

    def test_findings_name_how_to_fix_every_error(self):
        ds_dir = self.initialised()
        semantic = ds_dir / "src" / "semantic.tokens.json"
        grey = {"colorSpace": "srgb", "components": [0.6, 0.6, 0.6], "hex": "#999999"}
        token = {"$value": grey, "$description": "Grey"}
        edit(semantic, lambda d: (
            d["content"].update({"x-note": token, "muted": token}),
            d.update(error={"$type": "color", "default": token})))
        edit(ds_dir / ds.CONFIG, lambda c: c["contrast"]["pairs"].append(
            {"foreground": "content.muted", "background": "surface.default"}))
        code, data = findings("check", ds_dir)
        self.assertEqual(code, 1)
        errors = errors_of(data)
        self.assertTrue(errors)
        self.assertEqual([f for f in errors if not f.get("hint")], [], "every error has a hint")
        by_where = {f["where"]: f for f in data["findings"]}
        miss = by_where["content.muted on surface.default [colorScheme=light]"]
        self.assertEqual(miss["message"], "2.84 : 1 is below 4.5 : 1 (text)")
        self.assertIn("change content.muted or surface.default in [colorScheme=light]", miss["hint"])
        self.assertIn("reaches 4.5 : 1", miss["hint"])
        self.assertIn("it has 2.84 : 1", miss["hint"])
        self.assertIn("add `- x-note: <why the vocabulary does not cover it>` to extensions.md",
                      by_where["content.x-note"]["hint"])
        self.assertIn("rename error.default", by_where["error.default"]["hint"])
        # The text output: `<level>: <where>: <message>` and an indented hint (spec/tooling.md).
        code, _, err = run("check", ds_dir)
        self.assertIn("error: content.muted on surface.default [colorScheme=light]: 2.84 : 1 "
                      "is below 4.5 : 1 (text)\n  hint: change content.muted or surface.default", err)
        self.assertIn("warning: content.x-note: the own name 'x-note' is not listed with a reason in "
                      "extensions.md\n  hint: add `- x-note:", err)
        self.assertTrue(err.endswith("check: 2 problem(s)\n"), err)

    def test_configuration_errors_name_the_field(self):
        ds_dir = self.initialised()
        edit(ds_dir / ds.CONFIG, lambda c: (c.pop("copyright"), c.update(licence="MIT OR X",
                                                                         outputs=["json"])))
        code, data = findings("check", ds_dir)
        self.assertEqual(code, 1)
        hints = {f["where"]: f["hint"] for f in errors_of(data)}
        self.assertIn("set copyright", hints["design-system.json"])
        self.assertIn("set licence", hints["design-system.json#/licence"])
        self.assertIn("css or ts", hints["design-system.json#/outputs"])
        (ds_dir / "VERSION").write_text("1.0\n")
        edit(ds_dir / ds.CONFIG, lambda c: c.update(copyright="2026 Example Co", licence="MIT",
                                                   outputs=["json", "contrast", "css"]))
        code, data = findings("check", ds_dir)
        self.assertIn("reuse download MIT", errors_of(data)[0]["hint"])
        shutil.copyfile(ROOT / "LICENSES" / "Apache-2.0.txt", ds_dir / "LICENSES" / "MIT.txt")
        code, data = findings("check", ds_dir)
        self.assertEqual(errors_of(data)[0]["where"], "VERSION")
        self.assertIn("0.1.0", errors_of(data)[0]["hint"])
        (ds_dir / ds.CONFIG).write_text("{")
        code, data = findings("build", ds_dir)
        self.assertEqual(code, 1, "invalid JSON is an error the adopter fixes")
        self.assertIn("JSON syntax", errors_of(data)[0]["hint"])

    def test_install_with_json_keeps_npm_off_stdout(self):
        bin_dir = self.root / "fake-bin"
        bin_dir.mkdir()
        npm = bin_dir / "npm"  # prints like npm and fails, offline
        npm.write_text(f"#!{sys.executable}\nimport sys\nprint('added 0 packages')\n"
                       "print('npm error network', file=sys.stderr)\nsys.exit(1)\n")
        npm.chmod(0o755)
        path = os.environ["PATH"]
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{path}"
        try:
            code, data = findings("install", self.root / "ds")
        finally:
            os.environ["PATH"] = path
        self.assertEqual(code, 2, "npm failed: the tool could not run")
        self.assertIn("npm error network", errors_of(data)[0]["message"])
        self.assertIn("network", errors_of(data)[0]["hint"])

    def test_exit_codes(self):
        code, data = findings("check", FIXTURE)
        self.assertEqual((code, data["command"], data["target"], data["findings"]),
                         (0, "check", str(FIXTURE), []))
        self.assertEqual((data["tool"], data["version"]), ("ds.py", ds.base_version()))
        code, data = findings("check", self.root / "nowhere")
        self.assertEqual(code, 2, "no design-system.json: the tool could not run")
        self.assertIn("ds.py init", data["findings"][0]["hint"])
        code, data = findings("bogus")
        self.assertEqual((code, data["command"]), (2, ""))
        code, data = findings("build", FIXTURE, "--unknown")
        self.assertEqual((code, data["command"]), (2, "build"))
        # A design system without Terrazzo: `install` is the hint, exit code 2.
        consumer = self.initialised()
        base = consumer / "external" / "design-system-base"
        loader = importlib.machinery.SourceFileLoader("build", str(ROOT / "scripts" / "build"))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader("build", loader))
        loader.exec_module(module)
        module.build(base)
        self.assertEqual((base / "schemas" / "common" / "v1" / "findings.schema.json")
                         .read_bytes(), (ROOT / "external" / "common" / "schemas" / "v1" /
                                         "findings.schema.json").read_bytes(),
                         "the release ships the findings schema next to the manifest schema")
        checked = subprocess.run([sys.executable, base / "tools" / "ds.py", "check", consumer,
                                  "--json"], capture_output=True, text=True)
        self.assertEqual(checked.returncode, 2, checked.stderr)
        data = json.loads(checked.stdout)
        self.assertEqual(sorted(e.message for e in FINDINGS.iter_errors(data)), [])
        self.assertEqual(errors_of(data)[0]["where"], ".ds-tools")
        self.assertIn("ds.py install", errors_of(data)[0]["hint"])
        # init copies the licence texts of a base vendored in the repository.
        fresh = self.separate("with-base")
        module.build(fresh / "external" / "design-system-base")
        written = subprocess.run([sys.executable, fresh / "external" / "design-system-base" /
                                  "tools" / "ds.py", "init", fresh, *LICENCE],
                                 capture_output=True, text=True)
        self.assertEqual(written.returncode, 0, written.stderr)
        self.assertTrue((fresh / "LICENSES" / "CC-BY-4.0.txt").is_file())


if __name__ == "__main__":
    unittest.main()
