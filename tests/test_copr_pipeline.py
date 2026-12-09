"""Regression tests for per-package COPR failure isolation."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

resolve = load("resolve-sources")
submit = load("submit-builds")

class FailureIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.report = self.root / "report.json"
        self.names = ["foot", "cockpit-file-sharing", "luciole"]
        for name in self.names:
            p = self.root / "packages" / name
            p.mkdir(parents=True)
            (p / "source.lock.json").write_text(json.dumps(
                {"package": name, "nvr": "old", "url": "old"}))

    def test_resolution_failure_skips_stale_lock_and_submits_others(self):
        def discovery(name):
            if name == "cockpit-file-sharing":
                raise OSError("API unavailable")
            return {"package": name, "nvr": "new", "url": "new"}
        with patch.object(resolve, "ROOT", self.root), \
             patch.object(resolve, "PACKAGES", self.names), \
             patch.object(resolve, "resolve", side_effect=discovery):
            resolve.main(self.report)
        report = json.loads(self.report.read_text())
        self.assertEqual(report["resolved"], ["foot", "luciole"])
        self.assertEqual(report["failed"], ["cockpit-file-sharing"])
        old = self.root / "packages/cockpit-file-sharing/source.lock.json"
        self.assertEqual(json.loads(old.read_text())["nvr"], "old")
        with patch.object(submit, "ROOT", self.root), \
             patch.dict(os.environ, {"COPR_CONFIG": "test"}), \
             patch.object(submit.subprocess, "check_output", return_value="a" * 40), \
             patch.object(submit, "missing_targets", return_value=["fedora-45-x86_64"]) as missing, \
             patch.object(submit.subprocess, "run") as run:
            with self.assertRaisesRegex(SystemExit, "Resolution failed: cockpit-file-sharing"):
                submit.main(self.report)
        self.assertEqual([c.args[0] for c in missing.call_args_list], ["foot", "luciole"])
        self.assertEqual(run.call_count, 2)

    def test_submission_failure_does_not_block_next_package(self):
        self.report.write_text(json.dumps({"resolved": ["foot", "luciole"], "failed": []}))
        with patch.object(submit, "ROOT", self.root), \
             patch.dict(os.environ, {"COPR_CONFIG": "test"}), \
             patch.object(submit.subprocess, "check_output", return_value="a" * 40), \
             patch.object(submit, "missing_targets", return_value=["fedora-45-x86_64"]), \
             patch.object(submit.subprocess, "run", side_effect=[OSError("COPR unavailable"), None]) as run:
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
        with patch.object(submit, "ROOT", self.root), \
             patch.dict(os.environ, {"COPR_CONFIG": "test", "FORCE_REBUILD": "false"}), \
             patch.object(submit.subprocess, "check_output", return_value="a" * 40), \
             patch.object(submit, "missing_targets", return_value=["epel-10-x86_64"]) as missing, \
             patch.object(submit.subprocess, "run") as run:
            submit.main(self.report)
        self.assertEqual(missing.call_args.args[2], ["epel-10-x86_64"])
        args = run.call_args.args[0]
        self.assertEqual(args[args.index("--chroot") + 1], "epel-10-x86_64")
        self.assertEqual(args.count("--chroot"), 1)
