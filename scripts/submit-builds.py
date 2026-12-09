#!/usr/bin/env python3
"""Submit missing package builds to COPR."""

import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request


ROOT = pathlib.Path(__file__).resolve().parents[1]
OWNER = "jiggol"
PROJECT = "favorites"
FEDORA_TARGETS = [
    "fedora-44-x86_64",
    "fedora-45-x86_64",
    "fedora-rawhide-x86_64",
]
COCKPIT_TARGETS = ["epel-10-x86_64"]
ACTIVE = {"pending", "starting", "running", "importing", "waiting", "forked"}


def api(endpoint, **params):
    query = urllib.parse.urlencode(params)
    url = f"https://copr.fedorainfracloud.org/api_3/{endpoint}?{query}"

    with urllib.request.urlopen(url, timeout=60) as response:
        return json.load(response)


def normalize(version):
    return re.sub(r"\.(?:fc\d+|el\d+(?:_\d+)?)$", "", version or "")


def chroot_state(build, chroots, target):
    state = chroots.get(target) if isinstance(chroots, dict) else None
    if isinstance(state, dict):
        state = state.get("state")

    if isinstance(state, str):
        return state

    if len(chroots) == 1:
        return build["state"]

    return api("build-chroot", build_id=build["id"], chrootname=target)["state"]


def missing_targets(name, lock, targets, force):
    remaining = set(targets)
    offset = 0
    limit = 100

    while remaining:
        items = api(
            "build/list",
            ownername=OWNER,
            projectname=PROJECT,
            packagename=name,
            limit=limit,
            offset=offset,
        )["items"]

        for build in items:
            source = build.get("source_package") or {}
            if normalize(source.get("version")) != lock["nvr"]:
                continue

            chroots = build.get("chroots") or []
            for target in remaining.intersection(chroots):
                state = chroot_state(build, chroots, target)
                if state in ACTIVE or (state == "succeeded" and not force):
                    remaining.remove(target)

        if len(items) < limit:
            break
        offset += len(items)

    return [target for target in targets if target in remaining]


def submit_package(name, config, ref, force):
    path = ROOT / "packages" / name / "source.lock.json"
    lock = json.loads(path.read_text())
    if lock["package"] != name:
        raise ValueError("Package name mismatch in lock")

    is_cockpit = name == "cockpit-file-sharing"
    targets = COCKPIT_TARGETS if is_cockpit else FEDORA_TARGETS
    selected = missing_targets(name, lock, targets, force)

    if not selected:
        print(name, lock["nvr"], "already built or queued", flush=True)
        return

    args = [
        "copr-cli", "--config", str(config), "buildscm",
        "--clone-url", "https://github.com/jiggol/rpm-builds.git",
        "--commit", ref,
        "--subdir", f"packages/{name}",
        "--spec", f"{name}.spec",
        "--method", "make_srpm",
        "--nowait",
    ]
    if is_cockpit:
        args += ["--enable-net", "on"]

    for target in selected:
        args += ["--chroot", target]

    print("Submitting", name, lock["nvr"], selected, flush=True)
    subprocess.run(args + [f"{OWNER}/{PROJECT}"], check=True)


def main(report_path):
    report = json.loads(report_path.read_text())
    resolved = report["resolved"]
    resolution_errors = report["failed"]

    if not resolved:
        raise SystemExit("No packages resolved: " + ", ".join(resolution_errors))

    ref = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    force = os.getenv("FORCE_REBUILD", "false").lower() == "true"
    errors = []

    with tempfile.TemporaryDirectory() as directory:
        config = pathlib.Path(directory) / "copr"
        config.write_text(os.environ.pop("COPR_CONFIG"))
        config.chmod(0o600)

        for name in sorted(resolved):
            try:
                submit_package(name, config, ref, force)
            except Exception as exc:
                print("ERROR:", name, str(exc), flush=True)
                errors.append(name)

    failures = []
    if resolution_errors:
        failures.append("Resolution failed: " + ", ".join(resolution_errors))
    if errors:
        failures.append("Submission failed: " + ", ".join(errors))

    if failures:
        raise SystemExit("; ".join(failures))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
