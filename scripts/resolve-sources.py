#!/usr/bin/env python3
"""Resolve upstream sources and lock them to a packaging commit."""

import datetime
import json
import pathlib
import re
import subprocess
import sys
import tempfile


from package_config import (
    ROOT, discover_packages, load_package, load_hooks, packaging_hash, validate_lock,
)

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def query_spec(spec, version, snapshot):
    content = spec.read_text()
    macros = {"upstream_version": version}

    if snapshot:
        macros["snapshot"] = snapshot

    for name, value in macros.items():
        pattern = rf"(?m)^%\{{!\?{name}:%global {name} [^}}]+\}}$"
        content, count = re.subn(pattern, f"%global {name} {value}", content)
        assert count == 1, spec

    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / spec.name
        path.write_text(content)
        return run(
            "rpmspec", "--define", "dist %{nil}", "-q", "--srpm",
            "--qf", "%{VERSION}-%{RELEASE}", str(path),
        )


def resolve_snapshot(cfg, url):
    with tempfile.TemporaryDirectory() as directory:
        command = ["git", "clone", "--quiet", "--depth", "1", "--no-checkout"]
        if cfg["branch"]:
            command += ["--branch", cfg["branch"]]

        subprocess.run(command + [url, directory], check=True)
        sha = run("git", "-C", directory, "rev-parse", "HEAD")

        source = run("git", "-C", directory, "show", "HEAD:" + cfg["version_file"])
        pattern = cfg["version_pattern"]
        version = re.search(pattern, source).group(1) if pattern else source

        timestamp = int(
            run("git", "-C", directory, "show", "-s", "--format=%ct", "HEAD")
        )
        stamp = datetime.datetime.fromtimestamp(
            timestamp, datetime.timezone.utc
        ).strftime("%Y%m%d%H%M%S")

    return version, sha, f"git{stamp}.{sha[:12]}"


def resolve_release(cfg, url):
    refs = {}
    for line in run("git", "ls-remote", "--tags", url).splitlines():
        sha, ref = line.split()
        refs[ref.removeprefix("refs/tags/")] = sha

    prefix = cfg["tag_prefix"]
    tags = [
        tag
        for tag in refs
        if tag.startswith(prefix) and SEMVER.fullmatch(tag[len(prefix):])
    ]
    tag = max(tags, key=lambda value: tuple(map(int, value[len(prefix):].split("."))))

    return tag[len(prefix):], refs.get(tag + "^{}", refs[tag]), ""


def checked_nvr(name, version, snapshot):
    spec = ROOT / "packages" / name / f"{name}.spec"
    nvr = query_spec(spec, version, snapshot)
    next_version = f"{int(version.split('.')[0]) + 1}.0.0"
    expected = f"{next_version}^{snapshot}-1" if snapshot else f"{next_version}-1"
    next_nvr = query_spec(spec, next_version, snapshot)
    if next_nvr != expected:
        raise ValueError(f"New upstream version must start at release 1: {next_nvr} (expected {expected})")

    return nvr


def check_specs():
    for name in discover_packages(ROOT):
        print("Checking", name, flush=True)
        cfg = load_package(name, ROOT)
        if cfg["source_type"] == "custom":
            continue
        directory = ROOT / "packages" / name
        path = directory / "source.lock.json"
        lock = json.loads(path.read_text()) if path.exists() else {}
        version = lock.get("version")
        if not version:
            spec = directory / f"{name}.spec"
            version = run("rpmspec", "-q", "--srpm", "--qf", "%{VERSION}", str(spec)).split("^")[0]
        snapshot = ""
        if cfg["tracking"] == "snapshot":
            snapshot = lock.get("snapshot") or "git20260101000000.aaaaaaaaaaaa"
        nvr = checked_nvr(name, version, snapshot)
        validate_lock(name, cfg, dict(package=name, version=version, nvr=nvr,
                                      url=cfg["upstream"], revision="a" * 40, snapshot=snapshot))


def check_upgrade(previous, candidate):
    import rpm

    old = ("0", *previous.rsplit("-", 1))
    new = ("0", *candidate.rsplit("-", 1))
    if rpm.labelCompare(new, old) < 0:
        raise ValueError(f"Refusing RPM downgrade: {previous} -> {candidate}")


def resolve(name):
    cfg = load_package(name, ROOT)
    if cfg["source_type"] == "custom":
        return load_hooks(ROOT / "packages" / name).resolve(name, cfg)

    url = cfg["upstream"]
    if cfg["tracking"] == "snapshot":
        version, sha, snapshot = resolve_snapshot(cfg, url)
    else:
        version, sha, snapshot = resolve_release(cfg, url)

    assert SEMVER.fullmatch(version) and re.fullmatch(r"[a-f0-9]{40}", sha)

    nvr = checked_nvr(name, version, snapshot)
    return dict(
        package=name,
        version=version,
        revision=sha,
        snapshot=snapshot,
        nvr=nvr,
        url=url,
    )


def main(report_path):
    resolved, failed = [], []

    packages = discover_packages(ROOT)
    for name in packages:
        try:
            path = ROOT / "packages" / name / "source.lock.json"
            old_lock = json.loads(path.read_text()) if path.is_file() else {}
            lock = resolve(name)
            cfg = load_package(name, ROOT)
            validate_lock(name, cfg, lock)
            previous = old_lock.get("nvr")
            if cfg["source_type"] != "custom" and previous and previous != lock["nvr"]:
                check_upgrade(previous, lock["nvr"])
            lock["packaging_hash"] = packaging_hash(name, ROOT)
            # A packaging or source change under an unchanged NVR would be
            # skipped as "already built" and never reach users.  Fail this
            # package (only) until its release is bumped.  Locks written
            # before packaging_hash existed establish the baseline.
            if old_lock.get("nvr") == lock["nvr"] and (
                (old_lock.get("packaging_hash")
                 and old_lock["packaging_hash"] != lock["packaging_hash"])
                or any(old_lock.get(key) != lock.get(key)
                       for key in ("revision", "url", "sha256")
                       if key in old_lock and key in lock)
            ):
                raise ValueError(
                    f"Packaging or source changed but NVR is still {lock['nvr']}; "
                    "bump packaging_revision (or the downstream release suffix)"
                )
            path.write_text(json.dumps(lock, sort_keys=True, indent=2) + "\n")

            resolved.append(name)
            print(name, lock["nvr"], lock.get("revision", lock["url"]), flush=True)
        except Exception as exc:
            failed.append(name)
            print("Resolution failed:", name, str(exc), flush=True)

    # Keep old locks for failed packages, but never submit them in this run.
    report = {"resolved": resolved, "failed": failed}
    report_path.write_text(json.dumps(report) + "\n")
    print(f"Resolved {len(resolved)}/{len(packages)} packages", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--check-specs"]:
        check_specs()
    else:
        main(pathlib.Path(sys.argv[1]))
