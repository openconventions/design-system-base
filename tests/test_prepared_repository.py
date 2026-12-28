"""A repository from someone else must not lead tools/ds.py out of it: nothing is written outside,
no foreign file reaches the release or a message, and no code of a commit runs."""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_adoption import LICENCE
from test_ds import FIXTURE, ds, edit, run

SECRET = "content of a file outside the repository"


def snapshot(folder):
    """Every path below a folder with the bytes of its files."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None
            for p in folder.rglob("*")}


@contextlib.contextmanager
def npm_stub(folder):
    """An npm on PATH that writes the pinned versions into node_modules/, offline, and the files it
    found to `found`."""
    folder.mkdir()
    npm = folder / "npm"
    npm.write_text(f"""#!{sys.executable}
import json, os, pathlib
pathlib.Path("found").write_text(" ".join(sorted(os.listdir("."))))
for key, meta in json.loads(pathlib.Path("package-lock.json").read_text())["packages"].items():
    if key.startswith("node_modules/"):
        path = pathlib.Path(key) / "package.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({{"version": meta["version"]}}))
""")
    npm.chmod(0o755)
    with mock.patch.dict(os.environ, PATH=f"{folder}{os.pathsep}{os.environ['PATH']}"):
        yield


class PreparedRepository(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.outside = self.root / "outside"
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text(SECRET + "\n")
        self.before = snapshot(self.outside)

    def tearDown(self):
        self.assertEqual(snapshot(self.outside), self.before, "nothing outside the repository changes")

    def fixture(self, name="ds"):
        target = self.root / name
        shutil.copytree(FIXTURE, target)
        return target

    def git(self, folder, *args):
        subprocess.run([shutil.which("git"), "-C", folder, *args], check=True, capture_output=True)

    # init

    def test_init_writes_nothing_through_a_link(self):
        def repository(name, *links):
            ds_dir = self.root / name
            shutil.copytree(FIXTURE / "external" / "brand", ds_dir / "external" / "brand")
            for path, target in links:
                (ds_dir / path).parent.mkdir(parents=True, exist_ok=True)
                (ds_dir / path).symlink_to(target)
            return ds_dir

        # A linked folder: nothing is written at all.
        for folder in ("src", "LICENSES", "scripts", "src/modes"):
            ds_dir = repository(f"folder-{folder.replace('/', '-')}", (folder, self.outside))
            code, _, err = run("init", ds_dir, "--dark", *LICENCE, "--force")
            self.assertEqual(code, 1, err)
            self.assertIn(f"error: {folder}: is a symbolic link; init writes nothing through it", err)
            self.assertFalse((ds_dir / ds.CONFIG).exists())
        # Linked files, dangling or not, count as present and stay as they are.
        ds_dir = repository("files", ("VERSION", self.outside / "new"), ("extensions.md", self.outside / "new2"),
                            (".gitignore", self.outside / "secret.txt"), ("AGENTS.md", self.outside / "secret.txt"))
        code, _, err = run("init", ds_dir, *LICENCE, "--force")
        self.assertEqual(code, 0, err)
        self.assertIn("note: VERSION: exists and was kept", err)
        self.assertIn("warning: .gitignore: is a symbolic link and was left as it is", err)
        self.assertIn("note: AGENTS.md: is a symbolic link and was left as it is", err)

    # install

    def test_install_writes_only_into_a_new_folder(self):
        with npm_stub(self.root / "bin"):
            linked = self.fixture("linked")
            (linked / ds.DS_TOOLS).symlink_to(self.outside)
            code, _, err = run("install", linked)
            self.assertEqual(code, 2, err)
            self.assertIn("error: .ds-tools: is a symbolic link", err)
            ds_dir = self.fixture()
            tools = ds_dir / ds.DS_TOOLS
            tools.mkdir()
            (tools / "node_modules").symlink_to(self.outside)
            (tools / "package.json").symlink_to(self.outside / "secret.txt")
            (tools / ".npmrc").write_text("registry=https://registry.example.com/\n")
            code, _, err = run("install", ds_dir)
            self.assertEqual(code, 0, err)
            self.assertEqual((tools / "found").read_text(), ".gitignore package-lock.json package.json")
            # A folder that is in Git is refused before anything in it changes.
            self.git(ds_dir, "init", "-q")
            self.git(ds_dir, "add", "-f", f"{ds.DS_TOOLS}/found")
            code, _, err = run("install", ds_dir)
            self.assertEqual(code, 2, err)
            self.assertIn("error: .ds-tools: is in Git", err)
            self.assertTrue((tools / "found").exists())

    def test_a_linked_design_folder_is_refused(self):
        victim = self.outside / "design"
        shutil.copytree(FIXTURE, victim)
        self.before = snapshot(self.outside)
        product = self.root / "product"
        product.mkdir()
        (product / "design").symlink_to(victim)
        for args in (["install"], ["check"], ["build"]):
            code, _, err = run(*args, product / "design")
            self.assertEqual(code, 1, args)
            self.assertIn("design: is a symbolic link to", err)

    # the guard against committed code

    def test_a_git_that_cannot_answer_stops_the_tool(self):
        ds_dir = self.fixture()
        self.assertFalse(ds.tracked(ds_dir, ds.DS_TOOLS), "no repository")
        (ds_dir / ".git").mkdir()
        self.assertFalse(ds.tracked(ds_dir, ds.DS_TOOLS), "an empty .git is no repository")
        self.git(ds_dir, "init", "-q")
        (ds_dir / ".DS-tools").mkdir()
        (ds_dir / ".DS-tools" / "cli.js").write_text("")
        self.assertFalse(ds.tracked(ds_dir, ds.DS_TOOLS))
        # Without the configuration of the machine, which may trust every folder, as in a CI job.
        with mock.patch.dict(os.environ, GIT_TEST_ASSUME_DIFFERENT_OWNER="1", GIT_CONFIG_GLOBAL=os.devnull,
                             GIT_CONFIG_NOSYSTEM="1"):
            with self.assertRaises(ds.Failure) as raised:
                ds.tracked(ds_dir, ds.DS_TOOLS)
            self.assertEqual(raised.exception.code, 2)
            self.assertIn("dubious ownership", str(raised.exception))
        with mock.patch.dict(os.environ, PATH=str(self.outside)), self.assertRaises(ds.Failure) as raised:
            ds.tracked(ds_dir, ds.DS_TOOLS)
        self.assertIn("git: not found", str(raised.exception))
        self.git(ds_dir, "add", "-f", ".DS-tools/cli.js")
        self.assertTrue(ds.tracked(ds_dir, ds.DS_TOOLS), "the same folder where letters have no case")
        # Also inside a Git hook, which gets variables of the command that runs it.
        for name, value in {"GIT_DIR": "missing", "GIT_WORK_TREE": "/", "GIT_COMMON_DIR": "missing",
                            "GIT_INDEX_FILE": "missing", "GIT_OBJECT_DIRECTORY": "missing", "GIT_PREFIX": "src/",
                            "GIT_LITERAL_PATHSPECS": "1", "GIT_GLOB_PATHSPECS": "1", "GIT_NOGLOB_PATHSPECS": "1",
                            "GIT_ICASE_PATHSPECS": "1"}.items():
            with self.subTest(name), mock.patch.dict(os.environ, {name: value}):
                self.assertTrue(ds.tracked(ds_dir, ds.DS_TOOLS))

    def test_programs_come_only_from_absolute_folders_of_path(self):
        planted = self.root / "bin" / "node"
        planted.parent.mkdir()
        planted.write_text("#!/bin/sh\n")
        planted.chmod(0o755)
        with contextlib.chdir(self.root):
            with mock.patch.dict(os.environ, PATH=f"bin{os.pathsep}{os.environ['PATH']}"):
                self.assertEqual(shutil.which("node"), "bin/node")
                self.assertTrue(os.path.isabs(ds.program("node")))
            with mock.patch.dict(os.environ, PATH="bin"):
                self.assertIsNone(ds.program("node"))

    # check and build

    def test_no_file_is_read_through_a_link(self):
        text = "LICENSES/LicenseRef-Example-Co.txt"
        cases = {text: self.outside / "secret.txt", "LICENSES": self.outside, "VERSION": self.outside / "secret.txt",
                 ds.CONFIG: self.outside / "secret.txt", "src/example.resolver.json": self.outside / "secret.txt"}
        shutil.copyfile(FIXTURE / text, self.outside / "LicenseRef-Example-Co.txt")
        self.before = snapshot(self.outside)
        for number, (name, target) in enumerate(cases.items()):
            with self.subTest(name):
                ds_dir = self.fixture(f"ds-{number}")
                path = ds_dir / name
                shutil.rmtree(path) if path.is_dir() else path.unlink()
                path.symlink_to(target)
                for command in ("check", "build"):
                    code, out, err = run(command, ds_dir)
                    self.assertEqual(code, 1, err)
                    self.assertIn("symbolic link", err)
                    self.assertNotIn(SECRET, out + err)
                self.assertFalse((ds_dir / "dist").exists())

    def test_token_files_lie_in_the_repository_and_refer_only_to_themselves(self):
        foreign = self.outside / "tokens.json"
        foreign.write_text(json.dumps({"space": {"$type": "dimension", "9": {"$value": {"value": 99, "unit": "px"}}}}))
        self.before = snapshot(self.outside)
        ds_dir = self.fixture()
        edit(ds_dir / "src" / "example.resolver.json", lambda d: d["sets"]["semantic"]["sources"].append(
            {"$ref": "../../outside/tokens.json"}))
        code, _, err = run("check", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("resolver: source ", err)
        self.assertIn("tokens.json lies outside the repository", err)
        for number, ref in enumerate(("http://127.0.0.1:9/x.json#/a", foreign.as_uri(), "primitive.json#/color",
                                      "../../../outside/tokens.json#/space/9/$value")):
            with self.subTest(ref):
                ds_dir = self.fixture(f"ref-{number}")
                edit(ds_dir / "src" / "semantic.json", lambda d: d["space"].update({"9": {"$value": {"$ref": ref}}}))
                with mock.patch.object(ds, "terrazzo", side_effect=AssertionError("Terrazzo would follow it")):
                    code, _, err = run("check", ds_dir)
                self.assertEqual(code, 1, err)
                self.assertIn(f"error: src/semantic.json: $ref {ref!r} leads out of the file", err)
        # Inline in the resolver, and hidden behind a second key of the same name.
        ds_dir = self.fixture("inline")
        edit(ds_dir / "src" / "example.resolver.json", lambda d: d["sets"]["semantic"]["sources"].append(
            {"space": {"9": {"$value": {"$ref": "https://example.com/x.json"}}}}))
        self.assertIn("src/example.resolver.json: $ref 'https://example.com/x.json' leads out", run("check", ds_dir)[2])
        ds_dir = self.fixture("twice")
        semantic = ds_dir / "src" / "semantic.json"
        semantic.write_text(semantic.read_text().replace(
            "{", '{ "x-y": { "$ref": "https://example.com/x.json", "$ref": "#/space" },', 1))
        self.assertIn("$ref 'https://example.com/x.json' leads out of the file", run("check", ds_dir)[2])

    def test_a_pointer_inside_a_token_file_still_works(self):
        ds_dir = self.fixture()
        edit(ds_dir / "src" / "semantic.json", lambda d: d["space"].update(
            {"8": {"$description": "Step", "$value": {"$ref": "#/space/6/$value"}}}))
        code, out, _ = run("check", ds_dir, "--json")
        self.assertEqual(code, 0, out)
        self.assertIn("values should ascend (24, 24)", out)

    def test_the_release_is_written_and_compared_only_in_the_repository(self):
        code, _, err = run("build", self.fixture("built"))
        self.assertEqual(code, 0, err)
        shutil.move(self.root / "built" / "dist", self.outside / "dist")
        self.before = snapshot(self.outside)
        cases = {"dist": None, "release": "release", "parent/dist": "parent/dist", "x/../release": "x/../release"}
        for number, (path, out) in enumerate(cases.items()):
            ds_dir = self.fixture(f"out-{number}")
            link = ds_dir / (Path(path).parts[0] if path == "parent/dist" else Path(path).name)
            link.symlink_to(self.outside if path == "parent/dist" else self.outside / "dist")
            for option in ([], ["--check"]):
                with self.subTest(path, option=option):
                    code, _, err = run("build", ds_dir, *option, *(["--out", ds_dir / out] if out else []))
                    self.assertEqual(code, 1, err)
                    self.assertIn("is a symbolic link; a release is written and compared only", err)
                    if out:
                        edit(ds_dir / ds.CONFIG, lambda d: d.update(out=out))
                        code, _, err = run("build", ds_dir, *option)
                        self.assertEqual(code, 1, err)
                        self.assertIn("is a symbolic link; a release is", err)
        ds_dir = self.fixture("away")
        edit(ds_dir / ds.CONFIG, lambda d: d.update(out="../outside/new"))
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("error: design-system.json: out ../outside/new lies outside the repository", err)
        code, _, err = run("build", ds_dir, "--out", self.root / "chosen")
        self.assertEqual(code, 0, "the person who runs the build may choose any folder")

    def test_a_linked_way_into_the_repository_does_not_hide_a_link_in_it(self):
        ds_dir = self.fixture()
        (self.root / "alias").symlink_to(ds_dir)
        code, _, err = run("build", ds_dir, "--out", self.root / "alias" / "release")
        self.assertEqual(code, 0, "the way to the repository may be a link")
        self.assertTrue((ds_dir / "release" / "manifest.json").is_file())
        (ds_dir / "away").symlink_to(self.outside)
        code, _, err = run("build", ds_dir, "--out", self.root / "alias" / "away" / "release")
        self.assertEqual(code, 1, err)
        self.assertIn("error: away: is a symbolic link; a release is written", err)

    def test_the_boundary_is_the_git_working_tree(self):
        def project(repository):
            """A design system in packages/ds/ that reads a file and writes a release elsewhere in the repository."""
            shutil.copytree(FIXTURE, repository / "packages" / "ds")
            ds_dir = repository / "packages" / "ds"
            (repository / "tokens").mkdir()
            shutil.move(ds_dir / "src" / "primitive.json", repository / "tokens" / "primitive.json")
            edit(ds_dir / "src" / "example.resolver.json", lambda d: d["sets"].update(
                primitive={"sources": [{"$ref": "../../../tokens/primitive.json"}]}))
            edit(ds_dir / ds.CONFIG, lambda d: d.update(out="../../dist/ds"))
            return ds_dir

        # Without Git the design system is its own folder.
        ds_dir = project(self.root / "plain")
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("out ../../dist/ds lies outside the repository", err)
        self.assertIn("tokens/primitive.json lies outside the repository", run("check", ds_dir)[2])
        # One repository with several projects.
        mono = self.root / "mono"
        ds_dir = project(mono)
        self.git(mono, "init", "-q")
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 0, err)
        self.assertEqual(ds.oc_release.verify(mono / "dist" / "ds"), [])
        self.assertEqual(run("build", ds_dir, "--check")[0], 0)
        shutil.rmtree(mono / "dist")
        (mono / "dist").symlink_to(self.outside)
        code, _, err = run("build", ds_dir)
        self.assertEqual(code, 1, err)
        self.assertIn("dist: is a symbolic link; a release is written", err)
        # A submodule and a linked working tree have a .git file; the repository around a submodule is
        # another one.
        shutil.rmtree(ds_dir)
        module = mono / "module"
        ds_dir = project(module)
        (module / ".git").write_text("gitdir: ../.git/modules/module\n")
        self.assertEqual(run("build", ds_dir)[0], 0)
        self.assertTrue((module / "dist" / "ds" / "manifest.json").is_file())
        edit(ds_dir / ds.CONFIG, lambda d: d.update(out="../../../release"))
        self.assertIn("lies outside the repository", run("build", ds_dir)[2])
        # design/ of a product: a submodule there does not cut the design system off from its product.
        design = self.root / "product" / "design"
        design.mkdir(parents=True)
        (design / ".git").write_text("gitdir: ../.git/modules/design\n")
        self.assertEqual(ds.boundary(design, {"placement": "embedded"}), design.parent)

    def test_build_check_follows_no_link_in_the_release(self):
        ds_dir = self.fixture()
        self.assertEqual(run("build", ds_dir)[0], 0)
        css = ds_dir / "dist" / "css" / "tokens.css"
        shutil.copyfile(css, self.outside / "tokens.css")
        self.before = snapshot(self.outside)
        css.unlink()
        css.symlink_to(self.outside / "tokens.css")
        code, _, err = run("build", ds_dir, "--check")
        self.assertEqual(code, 1, err)
        self.assertIn("dist/css/tokens.css: differs from a fresh build", err)


if __name__ == "__main__":
    unittest.main()
