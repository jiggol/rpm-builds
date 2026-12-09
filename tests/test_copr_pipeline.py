"""Regression tests for source resolution and COPR build submission."""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


resolve = load("resolve-sources")
submit = load("submit-builds")
adapt = load("adapt-cockpit-spec")


class FailureIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.root = Path(self.tmp.name)
        self.report = self.root / "report.json"
        self.names = ["foot", "cockpit-file-sharing", "luciole"]

        for name in self.names:
            path = self.root / "packages" / name
            path.mkdir(parents=True)
            (path / "source.lock.json").write_text(
                json.dumps({"package": name, "nvr": "old", "url": "old"})
            )

    def test_resolution_failure_skips_stale_lock_and_submits_others(self):
        def discovery(name):
            if name == "cockpit-file-sharing":
                raise OSError("API unavailable")
            return {"package": name, "nvr": "new", "url": "new"}

        with (
            patch.object(resolve, "ROOT", self.root),
            patch.object(resolve, "PACKAGES", self.names),
            patch.object(resolve, "resolve", side_effect=discovery),
        ):
            resolve.main(self.report)

        report = json.loads(self.report.read_text())
        self.assertEqual(report["resolved"], ["foot", "luciole"])
        self.assertEqual(report["failed"], ["cockpit-file-sharing"])

        old = self.root / "packages/cockpit-file-sharing/source.lock.json"
        self.assertEqual(json.loads(old.read_text())["nvr"], "old")

        with (
            patch.object(submit, "ROOT", self.root),
            patch.dict(os.environ, {"COPR_CONFIG": "test"}),
            patch.object(submit.subprocess, "check_output", return_value="a" * 40),
            patch.object(
                submit, "missing_targets", return_value=["fedora-45-x86_64"]
            ) as missing,
            patch.object(submit.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(SystemExit, "Resolution failed: cockpit-file-sharing"):
                submit.main(self.report)

        self.assertEqual([call.args[0] for call in missing.call_args_list], ["foot", "luciole"])
        self.assertEqual(run.call_count, 2)

    def test_submission_failure_does_not_block_next_package(self):
        self.report.write_text(json.dumps({"resolved": ["foot", "luciole"], "failed": []}))

        with (
            patch.object(submit, "ROOT", self.root),
            patch.dict(os.environ, {"COPR_CONFIG": "test"}),
            patch.object(submit.subprocess, "check_output", return_value="a" * 40),
            patch.object(submit, "missing_targets", return_value=["fedora-45-x86_64"]),
            patch.object(
                submit.subprocess, "run", side_effect=[OSError("COPR unavailable"), None]
            ) as run,
        ):
            with self.assertRaisesRegex(SystemExit, "Submission failed: foot"):
                submit.main(self.report)

        self.assertEqual(run.call_count, 2)

    def test_all_resolutions_failed(self):
        self.report.write_text(json.dumps({"resolved": [], "failed": self.names}))

        with patch.object(submit.subprocess, "run") as run:
            with self.assertRaisesRegex(SystemExit, "No packages resolved"):
                submit.main(self.report)

        run.assert_not_called()

    def test_cockpit_uses_epel_10_only(self):
        self.report.write_text(json.dumps({"resolved": ["cockpit-file-sharing"], "failed": []}))

        with (
            patch.object(submit, "ROOT", self.root),
            patch.dict(os.environ, {"COPR_CONFIG": "test", "FORCE_REBUILD": "false"}),
            patch.object(submit.subprocess, "check_output", return_value="a" * 40),
            patch.object(
                submit, "missing_targets", return_value=["epel-10-x86_64"]
            ) as missing,
            patch.object(submit.subprocess, "run") as run,
        ):
            submit.main(self.report)

        self.assertEqual(missing.call_args.args[2], ["epel-10-x86_64"])
        args = run.call_args.args[0]
        self.assertEqual(args[args.index("--chroot") + 1], "epel-10-x86_64")
        self.assertEqual(args.count("--chroot"), 1)
        self.assertEqual(args[args.index("--enable-net") + 1], "on")


class BuildTargets(unittest.TestCase):
    def test_new_chroot_is_not_skipped_by_old_success(self):
        build = {
            "source_package": {"version": "4.6.4-1.1.el10"},
            "chroots": ["alma+epel-10-x86_64_v2"],
            "state": "succeeded",
        }
        targets = ["epel-10-x86_64"]

        with patch.object(submit, "api", return_value={"items": [build]}):
            selected = submit.missing_targets(
                "cockpit-file-sharing", {"nvr": "4.6.4-1.1"}, targets, False
            )

        self.assertEqual(selected, targets)

    def test_force_rebuild_keeps_active_chroots_excluded(self):
        build = {
            "source_package": {"version": "1.2.3-1.fc45"},
            "chroots": {
                "fedora-44-x86_64": {"state": "running"},
                "fedora-45-x86_64": {"state": "succeeded"},
            },
        }
        targets = submit.FEDORA_TARGETS

        with patch.object(submit, "api", return_value={"items": [build]}):
            normal = submit.missing_targets("foot", {"nvr": "1.2.3-1"}, targets, False)
            forced = submit.missing_targets("foot", {"nvr": "1.2.3-1"}, targets, True)

        self.assertEqual(normal, ["fedora-rawhide-x86_64"])
        self.assertEqual(forced, ["fedora-45-x86_64", "fedora-rawhide-x86_64"])


class SpecPreparation(unittest.TestCase):
    def test_query_spec_replaces_pinned_macros(self):
        with tempfile.TemporaryDirectory() as directory:
            spec = Path(directory) / "foot-git.spec"
            spec.write_text(
                "%{!?upstream_version:%global upstream_version 0.0.0}\n"
                "%{!?snapshot:%global snapshot old}\n"
            )

            def query(*args):
                self.assertEqual(
                    Path(args[-1]).read_text(),
                    "%global upstream_version 1.2.3\n%global snapshot git123\n",
                )
                return "1.2.3-1"

            with patch.object(resolve, "run", side_effect=query):
                self.assertEqual(resolve.query_spec(spec, "1.2.3", "git123"), "1.2.3-1")

    def test_annotated_release_uses_peeled_commit(self):
        refs = (
            "a" * 40 + "\trefs/tags/v1.2.3\n"
            + "b" * 40 + "\trefs/tags/v1.10.0\n"
            + "c" * 40 + "\trefs/tags/v1.10.0^{}\n"
        )

        with patch.object(resolve, "run", return_value=refs):
            version, sha, snapshot = resolve.resolve_release("umbriel", "unused")

        self.assertEqual((version, sha, snapshot), ("1.10.0", "c" * 40, ""))

    def test_cockpit_spec_preserves_toolchain_and_release(self):
        source = (
            "Release: 1%{?dist}\n%description\nExample\n"
            "%build\nOS_PACKAGE_RELEASE=el9 make\n%install\nmake install\n"
        )
        result = adapt.adapt_spec(source)

        self.assertIn("Release: 1.1%{?dist}", result)
        self.assertIn("OS_PACKAGE_RELEASE=el10", result)
        self.assertIn("BuildRequires: make, git", result)
        self.assertIn("corepack prepare yarn@4.6.0 --activate", result)
        self.assertEqual(result.count(adapt.NODE_PATH), 2)
