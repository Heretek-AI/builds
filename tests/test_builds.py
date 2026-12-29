"""Tests of builds.py that need no network, container or compiler. Run: python3 -m unittest discover tests"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import builds


class Recipes(unittest.TestCase):
    def test_every_recipe_loads(self):
        self.assertTrue(builds.recipe_names())
        for name in builds.recipe_names():
            with self.subTest(name):
                builds.load(name)

    def test_unknown_or_unsafe_names_are_refused(self):
        for name in ("nope", "../recipes/libosmos", ""):
            with self.subTest(name), self.assertRaises(builds.BuildError):
                builds.load(name)


class Tags(unittest.TestCase):
    PATTERN = r"v(\d+\.\d+\.\d+)"

    def test_highest_version_wins_not_the_last_listed(self):
        self.assertEqual(builds.newest_tag(["v0.10.0", "v0.9.2", "v0.9.10"], self.PATTERN), ("v0.10.0", "0.10.0"))

    def test_prereleases_and_other_tags_are_ignored(self):
        self.assertEqual(builds.newest_tag(["v1.0.0", "v2.0.0-rc.1", "lib-v3.0.0"], self.PATTERN), ("v1.0.0", "1.0.0"))

    def test_no_match_is_an_error(self):
        with self.assertRaises(builds.BuildError):
            builds.newest_tag(["nightly"], self.PATTERN)


class Plan(unittest.TestCase):
    def plan(self, released, force=False):
        recipe = {**builds.load("libosmos"), "revision": 2}
        with mock.patch.object(builds, "load", return_value=recipe), \
                mock.patch.object(builds, "resolve", return_value=("v1.2.3", "1.2.3")), \
                mock.patch.object(builds, "is_released", side_effect=lambda tag: tag in released):
            return [job["tag"] for job in builds.plan(["libosmos"], force)]

    def test_builds_what_has_no_release_yet(self):
        self.assertEqual(self.plan(set()), ["libosmos-1.2.3-2"])

    def test_skips_what_is_released(self):
        self.assertEqual(self.plan({"libosmos-1.2.3-2"}), [])

    def test_a_raised_revision_is_built_again(self):
        self.assertEqual(self.plan({"libosmos-1.2.3-1"}), ["libosmos-1.2.3-2"])

    def test_force_builds_it_anyway(self):
        self.assertEqual(self.plan({"libosmos-1.2.3-2"}, force=True), ["libosmos-1.2.3-2"])

    def test_an_api_failure_is_not_taken_for_no_release(self):
        broken = subprocess.CompletedProcess([], 1, "", "gh: Bad gateway (HTTP 502)")
        with mock.patch.dict("os.environ", GITHUB_REPOSITORY="o/r"), \
                mock.patch.object(builds.subprocess, "run", return_value=broken), \
                self.assertRaises(builds.BuildError):
            builds.is_released("x-1.0.0-1")


class Checks(unittest.TestCase):
    def test_reads_needed_and_rpath(self):
        text = (" 0x1 (NEEDED)  Shared library: [libamdhip64.so.7]\n"
                " 0x1d (RUNPATH)  Library runpath: [$ORIGIN/../lib]\n")
        self.assertEqual(builds.parse_dynamic(text), (["libamdhip64.so.7"], ["$ORIGIN/../lib"]))

    def test_symbols_newer_than_ubuntu_2204_are_found(self):
        self.assertEqual(builds.too_new("GLIBC_2.35 GLIBC_2.38 GLIBCXX_3.4.30 GLIBCXX_3.4.32 GLIBC_2.2.5"),
                         ["GLIBCXX_3.4.32", "GLIBC_2.38"])

    def check(self, dynamic, program=b"\x7fELF amdgcn-amd-amdhsa--gfx1151", symbols=""):
        recipe = {"programs": ["bin/x"], "gpu": {"target": "gfx1151", "programs": ["bin/x"]}}
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            for folder in ("bin", "lib", "licenses"):
                (bundle / folder).mkdir()
            (bundle / "licenses" / "LICENSE").touch()
            (bundle / "lib" / "libhere.so.1").touch()
            (bundle / "bin" / "x").write_bytes(program)
            (bundle / "bin" / "x").chmod(0o755)
            with mock.patch.object(builds, "dynamic", return_value=dynamic), \
                    mock.patch.object(builds, "output", return_value=symbols):
                return builds.check_bundle(bundle, recipe)

    def test_a_good_bundle_has_no_problems(self):
        self.assertEqual(self.check((["libhere.so.1", "libc.so.6"], ["$ORIGIN/../lib"])), [])

    def test_each_problem_is_reported(self):
        for problem, args in {
            "libgone.so.1": ((["libgone.so.1"], []),),
            "/opt/rocm/lib": (([], ["$ORIGIN/../lib:/opt/rocm/lib"]),),
            "GLIBC_2.38": (([], []), b"\x7fELF amdgcn-amd-amdhsa--gfx1151", "GLIBC_2.38"),
            "no GPU code": (([], []), b"\x7fELF amdgcn-amd-amdhsa--gfx1100"),
        }.items():
            with self.subTest(problem):
                found = self.check(*args)
                self.assertEqual(len(found), 1, found)
                self.assertIn(problem, found[0])


class Packing(unittest.TestCase):
    def test_the_same_files_make_the_same_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "x-1.0.0-1"
            bundle.mkdir()
            (bundle / "file").write_text("x")
            first = builds.sha256(builds.pack(bundle, Path(tmp) / "a"))
            (bundle / "file").touch()
            second = builds.sha256(builds.pack(bundle, Path(tmp) / "b"))
            self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
