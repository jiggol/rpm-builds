"""Regression tests for source resolution and COPR build submission."""

import importlib.util
import json
import os
import tempfile
import sys
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import package_config


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


resolve = load("resolve-sources")
submit = load("submit-builds")
prepare = load("prepare-srpm")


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
            (path / f"{name}.spec").touch()
            cfg = {"upstream": f"https://example.org/{name}.git"}
            if name == "cockpit-file-sharing":
                cfg.update(targets=["epel-10-x86_64"], enable_net=True)
            (path / "package.json").write_text(json.dumps(cfg))
            (path / "source.lock.json").write_text(json.dumps(self.lock(name, "1.2.3-1")))

    def lock(self, name, nvr):
        cfg = package_config.load_package(name, self.root)
        return {"package": name, "version": "1.2.3", "nvr": nvr,
                "url": cfg.get("upstream", "https://example.org/upstream.src.rpm"),
                "revision": "a" * 40, "snapshot": ""}

    def test_resolution_failure_skips_stale_lock_and_submits_others(self):
        def discovery(name):
            if name == "cockpit-file-sharing":
                raise OSError("API unavailable")
            return self.lock(name, "1.2.3-2")

        with (
            patch.object(resolve, "ROOT", self.root),
            patch.object(resolve, "discover_packages", return_value=self.names),
            patch.object(resolve, "resolve", side_effect=discovery),
            patch.object(resolve, "check_upgrade"),
        ):
            resolve.main(self.report)

        report = json.loads(self.report.read_text())
        self.assertEqual(report["resolved"], ["foot", "luciole"])
        self.assertEqual(report["failed"], ["cockpit-file-sharing"])

        old = self.root / "packages/cockpit-file-sharing/source.lock.json"
        self.assertEqual(json.loads(old.read_text())["nvr"], "1.2.3-1")

        with (
            patch.object(submit, "ROOT", self.root),
            patch.dict(os.environ, {"COPR_CONFIG": "test"}),
            patch.object(submit.subprocess, "check_output", return_value="a" * 40),
            patch.object(
                submit, "missing_targets", return_value=(["fedora-45-x86_64"], {})
            ) as missing,
            patch.object(submit.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(SystemExit, "Resolution failed: cockpit-file-sharing"):
                submit.main(self.report)

        self.assertEqual([call.args[0] for call in missing.call_args_list], ["foot", "luciole"])
        self.assertEqual(run.call_count, 2)

    def test_partial_submission_summary(self):
        self.report.write_text(json.dumps({"resolved": ["foot"], "failed": []}))
        summary = self.root / "summary"
        targets = (["fedora-45-x86_64"], {"fedora-44-x86_64": 3})
        with (
            patch.object(submit, "ROOT", self.root),
            patch.dict(os.environ, {"COPR_CONFIG": "test", "GITHUB_STEP_SUMMARY": str(summary)}),
            patch.object(submit.subprocess, "check_output", return_value="a" * 40),
            patch.object(submit, "missing_targets", return_value=targets),
            patch.object(submit.subprocess, "run") as run,
            self.assertRaisesRegex(SystemExit, "Blocked: foot"),
        ):
            submit.main(self.report)
        run.assert_called_once()
        self.assertIn("fedora-45-x86_64", run.call_args.args[0])
        self.assertNotIn("fedora-44-x86_64", run.call_args.args[0])
        output = summary.read_text()
        self.assertIn("Submitted: foot (fedora-45-x86_64)", output)
        self.assertIn("Blocked: foot (fedora-44-x86_64, 3 failures)", output)
        self.assertNotIn("Submission failed", output)
        self.assertIn("Already built or queued: 0", output)

    def test_submission_failure_does_not_block_next_package(self):
        self.report.write_text(json.dumps({"resolved": ["foot", "luciole"], "failed": []}))

        with (
            patch.object(submit, "ROOT", self.root),
            patch.dict(os.environ, {"COPR_CONFIG": "test"}),
            patch.object(submit.subprocess, "check_output", return_value="a" * 40),
            patch.object(submit, "missing_targets", return_value=(["fedora-45-x86_64"], {})),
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
                submit, "missing_targets", return_value=(["epel-10-x86_64"], {})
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
            selected, blocked = submit.missing_targets(
                "cockpit-file-sharing", {"nvr": "4.6.4-1.1"}, targets, False
            )

        self.assertEqual(selected, targets)
        self.assertEqual(blocked, {})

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
            normal, _ = submit.missing_targets("foot", {"nvr": "1.2.3-1"}, targets, False)
            forced, _ = submit.missing_targets("foot", {"nvr": "1.2.3-1"}, targets, True)

        self.assertEqual(normal, ["fedora-rawhide-x86_64"])
        self.assertEqual(forced, ["fedora-45-x86_64", "fedora-rawhide-x86_64"])

    def test_repeated_failures_stop_resubmission(self):
        builds = [
            {
                "source_package": {"version": "1.2.3-1.fc45"},
                "chroots": ["fedora-45-x86_64"],
                "state": "failed",
            }
            for _ in range(submit.MAX_FAILED_ATTEMPTS)
        ]
        targets = ["fedora-45-x86_64"]

        with patch.object(submit, "api", return_value={"items": builds}):
            selected, blocked = submit.missing_targets(
                "foot", {"nvr": "1.2.3-1"}, targets, False
            )
            forced, forced_blocked = submit.missing_targets(
                "foot", {"nvr": "1.2.3-1"}, targets, True
            )

        self.assertEqual(selected, [])
        self.assertEqual(blocked, {"fedora-45-x86_64": submit.MAX_FAILED_ATTEMPTS})
        self.assertEqual(forced, targets)
        self.assertEqual(forced_blocked, {})


class PackagingChange(unittest.TestCase):
    def test_packaging_change_without_release_bump_fails_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "packages" / "example"
            directory.mkdir(parents=True)
            (directory / "example.spec").write_text("Name: example\n")
            (directory / "package.json").write_text(
                json.dumps({"upstream": "https://example.org/example.git"})
            )
            lock = {
                "package": "example", "version": "1.2.3", "nvr": "1.2.3-1",
                "url": "https://example.org/example.git",
                "revision": "a" * 40, "snapshot": "",
                "packaging_hash": package_config.packaging_hash("example", root),
            }
            (directory / "source.lock.json").write_text(json.dumps(lock))
            # Change the recipe without bumping the release.
            (directory / "example.spec").write_text("Name: example\n# changed\n")
            report = root / "report.json"

            with (patch.object(resolve, "ROOT", root),
                  patch.object(resolve, "resolve", return_value=dict(lock))):
                resolve.main(report)

            self.assertEqual(
                json.loads(report.read_text()),
                {"resolved": [], "failed": ["example"]},
            )
            # The old lock is kept so the change is not silently accepted.
            self.assertEqual(
                json.loads((directory / "source.lock.json").read_text()), lock
            )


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
            version, sha, snapshot = resolve.resolve_release({"tag_prefix": "v"}, "unused")

        self.assertEqual((version, sha, snapshot), ("1.10.0", "c" * 40, ""))



class PackageDiscovery(unittest.TestCase):
    def test_add_and_remove_without_script_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "packages" / "new-package"
            directory.mkdir(parents=True)
            (directory / "new-package.spec").write_text(
                "%{!?upstream_version:%global upstream_version 0.0.0}\n"
            )
            self.assertEqual(package_config.discover_packages(root), [])
            (directory / "package.json").write_text(json.dumps(
                {"upstream": "https://example.org/new-package.git"}
            ))
            self.assertEqual(package_config.discover_packages(root), ["new-package"])
            cfg = package_config.load_package("new-package", root)
            self.assertEqual(cfg["targets"], package_config.FEDORA_TARGETS)
            self.assertFalse(cfg["enable_net"])
            lock = {"package": "new-package", "version": "1.2.3", "nvr": "1.2.3-1",
                    "url": cfg["upstream"], "revision": "a" * 40, "snapshot": ""}
            report = root / "report.json"
            with (patch.object(resolve, "ROOT", root),
                  patch.object(resolve, "resolve_release", return_value=("1.2.3", "a" * 40, "")),
                  patch.object(resolve, "query_spec", side_effect=["1.2.3-1", "2.0.0-1"])):
                resolve.main(report)
            self.assertEqual(json.loads(report.read_text())["resolved"], ["new-package"])
            written = json.loads((directory / "source.lock.json").read_text())
            self.assertEqual(
                written,
                {**lock, "packaging_hash": package_config.packaging_hash("new-package", root)},
            )
            with (patch.object(submit, "ROOT", root),
                  patch.object(submit, "missing_targets", return_value=(["fedora-45-x86_64"], {})),
                  patch.object(submit.subprocess, "run") as run):
                submit.submit_package("new-package", root / "copr", "b" * 40, False)
            self.assertIn("packages/new-package", run.call_args.args[0])
            self.assertNotIn("--enable-net", run.call_args.args[0])
            output = root / "new.spec"
            prepare.prepare_spec(directory / "new-package.spec", output, cfg, lock)
            self.assertEqual(output.read_text(), "%global upstream_version 1.2.3\n")
            shutil.rmtree(directory)
            with patch.object(resolve, "ROOT", root):
                resolve.main(report)
            self.assertEqual(json.loads(report.read_text()), {"resolved": [], "failed": []})
            with patch.object(submit.subprocess, "run") as run:
                submit.main(report)
            run.assert_not_called()

    def test_manifest_controls_custom_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "packages" / "other"
            directory.mkdir(parents=True)
            (directory / "other.spec").touch()
            (directory / "package.json").write_text(json.dumps({
                "upstream": "https://example.org/other.git",
                "targets": ["epel-10-x86_64"], "enable_net": True
            }))
            (directory / "source.lock.json").write_text(json.dumps({
                "package": "other", "version": "1.2.3", "nvr": "1.2.3-1",
                "url": "https://example.org/other.git", "revision": "a" * 40, "snapshot": ""
            }))
            with (patch.object(submit, "ROOT", root),
                  patch.object(submit, "missing_targets", return_value=(["epel-10-x86_64"], {})) as missing,
                  patch.object(submit.subprocess, "run") as run):
                submit.submit_package("other", root / "copr", "b" * 40, False)
            self.assertEqual(missing.call_args.args[2], ["epel-10-x86_64"])
            self.assertIn("--enable-net", run.call_args.args[0])


    def test_invalid_manifest_is_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("broken", "valid"):
                directory = root / "packages" / name
                directory.mkdir(parents=True)
                (directory / f"{name}.spec").touch()
                (directory / "package.json").write_text(
                    "{" if name == "broken" else '{"upstream": "https://example.org/valid.git"}'
                )
            report = root / "report.json"
            with (patch.object(resolve, "ROOT", root),
                  patch.object(resolve, "resolve_release", return_value=("1.2.3", "a" * 40, "")),
                  patch.object(resolve, "query_spec", side_effect=["1.2.3-1", "2.0.0-1"])):
                resolve.main(report)
            self.assertEqual(json.loads(report.read_text()), {"resolved": ["valid"], "failed": ["broken"]})

    def test_custom_package_hooks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "packages" / "special"
            directory.mkdir(parents=True)
            (directory / "special.spec").touch()
            (directory / "package.json").write_text('{"source_type": "custom"}')
            (directory / "hooks.py").write_text(
                "def resolve(name, cfg):\n"
                "    return dict(package=name, version='1.2.3', nvr='1.2.3-1', url='https://example.org/src.rpm')\n"
                "def prepare(name, cfg, lock, topdir, output):\n"
                "    output.write_text('custom spec')\n"
            )
            with patch.object(resolve, "ROOT", root):
                lock = resolve.resolve("special")
            cfg = package_config.load_package("special", root)
            package_config.validate_lock("special", cfg, lock)
            output = root / "output.spec"
            package_config.load_hooks(directory).prepare("special", cfg, lock, root, output)
            self.assertEqual(output.read_text(), "custom spec")

    def test_git_archive_and_extra_sources(self):
        import subprocess
        import tarfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            upstream = root / "upstream-repo"
            upstream.mkdir()
            subprocess.run(["git", "init", "-q", str(upstream)], check=True)
            (upstream / "hello").write_text("hello")
            subprocess.run(["git", "-C", str(upstream), "add", "hello"], check=True)
            subprocess.run(["git", "-C", str(upstream), "-c", "user.name=Test",
                            "-c", "user.email=test@example.org", "commit", "-qm", "test"], check=True)
            revision = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
            package = root / "package"
            package.mkdir()
            (package / "extra.patch").write_text("patch")
            topdir = root / "rpm"
            (topdir / "SOURCES").mkdir(parents=True)
            cfg = {"source_name": "example", "source_type": "git", "extra_sources": ["extra.patch"]}
            lock = {"version": "1.2.3", "revision": revision, "url": str(upstream)}
            prepare.prepare_sources(package, topdir, cfg, lock)
            with tarfile.open(topdir / "SOURCES/example-1.2.3.tar.gz") as tar:
                self.assertEqual(tar.extractfile("example-1.2.3/hello").read(), b"hello")
            self.assertEqual((topdir / "SOURCES/extra.patch").read_text(), "patch")



class PackagingRevision(unittest.TestCase):
    def make_package(self, root, name, *, snapshot=False, release="1"):
        directory = root / "packages" / name
        directory.mkdir(parents=True)
        manifest = {"upstream": f"https://example.org/{name}.git"}
        if snapshot:
            manifest["tracking"] = "snapshot"
        (directory / "package.json").write_text(json.dumps(manifest))
        macros = "%{!?upstream_version:%global upstream_version 1.2.3}\n"
        version = "%{upstream_version}"
        if snapshot:
            macros += "%{!?snapshot:%global snapshot git0.unknown}\n"
            version += "^%{snapshot}"
        (directory / f"{name}.spec").write_text(
            macros
            + f"Name: {name}\nVersion: {version}\nRelease: {release}%{{?dist}}\n"
            + "Summary: Test package\nLicense: MIT\n%description\nTest\n%files\n"
        )
        return directory

    def test_release_reset_and_invalid_spec_are_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            invalid_manifest = self.make_package(root, "invalid-manifest")
            (invalid_manifest / "package.json").write_text("{")
            invalid_spec = self.make_package(root, "invalid-spec")
            (invalid_spec / "invalid-spec.spec").write_text("Name: invalid-spec\n")
            wrong_release = self.make_package(root, "wrong-release", release="4")
            valid = self.make_package(root, "valid")

            # Keep a previous lock for the failed package; it must not be submitted.
            cfg = package_config.load_package("wrong-release", root)
            stale = {"package": "wrong-release", "version": "1.2.3",
                     "nvr": "1.2.3-4", "url": cfg["upstream"],
                     "revision": "a" * 40, "snapshot": ""}
            (wrong_release / "source.lock.json").write_text(json.dumps(stale))

            def query(*args):
                # The actual query_spec still checks and replaces the macros.
                spec = Path(args[-1])
                content = spec.read_text()
                version = content.split("%global upstream_version ", 1)[1].splitlines()[0]
                release = "4" if spec.stem == "wrong-release" else "1"
                return f"{version}-{release}"

            report = root / "report.json"
            with (patch.object(resolve, "ROOT", root),
                  patch.object(resolve, "resolve_release", return_value=("1.2.3", "b" * 40, "")),
                  patch.object(resolve, "run", side_effect=query)):
                resolve.main(report)

            self.assertEqual(json.loads(report.read_text()), {
                "resolved": ["valid"],
                "failed": ["invalid-manifest", "invalid-spec", "wrong-release"],
            })
            self.assertEqual(json.loads((valid / "source.lock.json").read_text())["nvr"], "1.2.3-1")
            self.assertEqual(json.loads((wrong_release / "source.lock.json").read_text()), stale)
            self.assertFalse((invalid_spec / "source.lock.json").exists())

    def test_snapshot_release_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_package(root, "example-git", snapshot=True)
            snapshot = "git20261219123456.aaaaaaaaaaaa"
            with (patch.object(resolve, "ROOT", root),
                  patch.object(resolve, "resolve_snapshot", return_value=("1.2.3", "a" * 40, snapshot)),
                  patch.object(resolve, "query_spec", side_effect=[
                      f"1.2.3^{snapshot}-4", f"2.0.0^{snapshot}-1"
                  ]) as query):
                lock = resolve.resolve("example-git")
            self.assertEqual(lock["nvr"], f"1.2.3^{snapshot}-4")
            self.assertEqual(query.call_args.args[1:], ("2.0.0", snapshot))

    @unittest.skipUnless(importlib.util.find_spec("rpm"), "python3-rpm is required")
    def test_rpm_downgrades_preserve_locks_and_isolate_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "report.json"
            previous = {}
            for name in ("removed-tag", "older-git", "upgrade", "lower-release"):
                git = name == "older-git"
                directory = self.make_package(root, name, snapshot=git)
                snapshot = "git20261219123456.aaaaaaaaaaaa" if git else ""
                version = "1.2.9" if name == "upgrade" else "1.2.10"
                nvr = version + ("^" + snapshot if git else "") + "-4"
                lock = dict(package=name, version=version, nvr=nvr, snapshot=snapshot,
                            revision="a" * 40, url=f"https://example.org/{name}.git")
                previous[name] = directory / "source.lock.json"
                previous[name].write_text(json.dumps(lock))

            def release(cfg, url):
                version = "1.2.9" if "removed-tag" in url else "1.2.10"
                return version, "b" * 40, ""

            def query(spec, version, snapshot):
                return version + ("^" + snapshot if snapshot else "") + "-1"

            before = {name: path.read_bytes() for name, path in previous.items()}
            with (patch.object(resolve, "ROOT", root),
                  patch.object(resolve, "resolve_release", side_effect=release),
                  patch.object(resolve, "resolve_snapshot", return_value=(
                      "1.2.10", "b" * 40, "git20261218123456.bbbbbbbbbbbb")),
                  patch.object(resolve, "query_spec", side_effect=query)):
                resolve.main(report)
            result = json.loads(report.read_text())
            self.assertEqual(result["resolved"], ["upgrade"])
            self.assertEqual(result["failed"], ["lower-release", "older-git", "removed-tag"])
            for name in result["failed"]:
                self.assertEqual(previous[name].read_bytes(), before[name])
            self.assertEqual(json.loads(previous["upgrade"].read_text())["nvr"], "1.2.10-1")

    @unittest.skipUnless(shutil.which("rpmspec"), "rpmspec is required")
    def test_offline_repository_checks(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(resolve, "ROOT", Path(tmp)):
            root = Path(tmp)
            stable = self.make_package(root, "stable", release="%{packaging_revision}")
            spec = stable / "stable.spec"
            spec.write_text("%global packaging_revision 1\n"
                            + spec.read_text().replace("Name:", (
                                '%if "%{upstream_version}" == "1.2.3"\n'
                                '%global packaging_revision 2\n%endif\nName:')))
            lock = stable / "source.lock.json"
            lock.write_text(json.dumps({"version": "1.2.3", "nvr": "1.2.3-1"}))
            self.make_package(root, "new-git", snapshot=True)
            self.make_package(root, "new")
            resolve.check_specs()
            self.assertEqual(json.loads(lock.read_text())["nvr"], "1.2.3-1")
            spec.write_text(spec.read_text().replace("License: MIT", "invalid SPEC"))
            with self.assertRaises(subprocess.CalledProcessError):
                resolve.check_specs()
            (stable / "package.json").write_text("{")
            with self.assertRaises(json.JSONDecodeError):
                resolve.check_specs()

    @unittest.skipUnless(shutil.which("rpmspec"), "rpmspec is required")
    def test_real_rpmspec_without_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_package(root, "stable")
            self.make_package(root, "snapshot-git", snapshot=True)
            self.make_package(root, "bad-release", release="4")
            snapshot = "git20261219123456.aaaaaaaaaaaa"
            report = root / "report.json"
            with (patch.object(resolve, "ROOT", root),
                  patch.object(resolve, "resolve_release", return_value=("1.2.3", "a" * 40, "")),
                  patch.object(resolve, "resolve_snapshot", return_value=("1.2.3", "a" * 40, snapshot))):
                resolve.main(report)
            self.assertEqual(json.loads(report.read_text()), {
                "resolved": ["snapshot-git", "stable"], "failed": ["bad-release"],
            })
            lock = json.loads((root / "packages/snapshot-git/source.lock.json").read_text())
            self.assertEqual(lock["nvr"], f"1.2.3^{snapshot}-1")


def load_tests(loader, tests, pattern):
    # Package-specific regression tests disappear along with their package.
    for path in sorted((ROOT / "packages").glob("*/test_*.py")):
        if not (path.parent / "package.json").is_file():
            continue
        spec = importlib.util.spec_from_file_location(f"{path.parent.name}_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tests.addTests(loader.loadTestsFromModule(module))
    return tests
