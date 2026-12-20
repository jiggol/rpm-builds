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


from package_config import ROOT, FEDORA_TARGETS, load_package, validate_lock

OWNER = "jiggol"
PROJECT = "favorites"
ACTIVE = {"pending", "starting", "running", "importing", "waiting", "forked"}
# Resubmitting a deterministically failing build every day only adds noise.
# After this many failed attempts for the same NVR and chroot, stop and
# report instead; a manual forced rebuild bypasses the cap.
MAX_FAILED_ATTEMPTS = 3
MONITOR_URL = f"https://copr.fedorainfracloud.org/coprs/{OWNER}/{PROJECT}/monitor/"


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
    """Return (targets to submit, {target: failed attempts}) for this NVR.

    Builds are listed newest first.  A target is decided once an active or
    succeeded build is seen, or once it has failed MAX_FAILED_ATTEMPTS
    times without succeeding (unless forced).
    """
    remaining = set(targets)
    selected = set()
    failures = {target: 0 for target in targets}
    blocked = {}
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
            for target in list(remaining.intersection(chroots)):
                state = chroot_state(build, chroots, target)
                if state in ACTIVE:
                    remaining.remove(target)
                elif state == "succeeded":
                    remaining.remove(target)
                    if force:
                        selected.add(target)
                elif state == "failed" and not force:
                    failures[target] += 1
                    if failures[target] >= MAX_FAILED_ATTEMPTS:
                        remaining.remove(target)
                        blocked[target] = failures[target]

        if len(items) < limit:
            break
        offset += len(items)

    selected |= remaining
    return [target for target in targets if target in selected], blocked


def submit_package(name, config, ref, force):
    path = ROOT / "packages" / name / "source.lock.json"
    lock = json.loads(path.read_text())
    cfg = load_package(name, ROOT)
    validate_lock(name, cfg, lock)
    targets = cfg["targets"]
    selected, blocked = missing_targets(name, lock, targets, force)

    if not selected and not blocked:
        print(name, lock["nvr"], "already built or queued", flush=True)
        return selected, blocked

    args = [
        "copr-cli", "--config", str(config), "buildscm",
        "--clone-url", "https://github.com/jiggol/rpm-builds.git",
        "--commit", ref,
        "--subdir", f"packages/{name}",
        "--spec", f"{name}.spec",
        "--method", "make_srpm",
        "--nowait",
    ]
    if cfg["enable_net"]:
        args += ["--enable-net", "on"]

    for target in selected:
        args += ["--chroot", target]

    if selected:
        print("Submitting", name, lock["nvr"], selected, flush=True)
        subprocess.run(args + [f"{OWNER}/{PROJECT}"], check=True)

    return selected, blocked


def main(report_path):
    report = json.loads(report_path.read_text())
    resolved = report["resolved"]
    resolution_errors = report["failed"]

    if not resolved:
        if resolution_errors:
            raise SystemExit("No packages resolved: " + ", ".join(resolution_errors))
        print("No packages configured; nothing to build.", flush=True)
        return

    ref = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    force = os.getenv("FORCE_REBUILD", "false").lower() == "true"
    errors = []
    submitted = []
    blocked_targets = []
    skipped = 0

    with tempfile.TemporaryDirectory() as directory:
        config = pathlib.Path(directory) / "copr"
        config.write_text(os.environ.pop("COPR_CONFIG"))
        config.chmod(0o600)

        for name in sorted(resolved):
            try:
                selected, blocked = submit_package(name, config, ref, force)
                if selected:
                    submitted.append(f"{name} ({', '.join(selected)})")
                elif not blocked:
                    skipped += 1
                for target, count in blocked.items():
                    blocked_targets.append(f"{name} ({target}, {count} failures)")
            except Exception as exc:
                print("ERROR:", name, str(exc), flush=True)
                errors.append(name)

    failures = []
    if resolution_errors:
        failures.append("Resolution failed: " + ", ".join(resolution_errors))
    if blocked_targets:
        failures.append("Blocked: " + ", ".join(blocked_targets))
        print(f"Check {MONITOR_URL} or manually run with rebuild enabled.", flush=True)
    if errors:
        failures.append("Submission failed: " + ", ".join(errors))

    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        lines = [
            "## COPR submission",
            "",
            f"- Submitted: {', '.join(submitted) or 'none'}",
            f"- Already built or queued: {skipped} package(s)",
        ]
        if failures:
            lines.append("- Failed: " + "; ".join(failures))
        lines.append(f"- Build results: {MONITOR_URL}")
        with open(summary, "a") as handle:
            handle.write("\n".join(lines) + "\n")

    if failures:
        raise SystemExit("; ".join(failures))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
