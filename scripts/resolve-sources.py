#!/usr/bin/env python3
"""Resolve upstream sources and lock them to a packaging commit."""

import datetime
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.request


ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGES = [
    "foot",
    "foot-git",
    "umbriel",
    "umbriel-git",
    "xdg-desktop-portal-umbriel",
    "xdg-desktop-portal-umbriel-git",
    "noctalia",
    "noctalia-git",
    "luciole",
    "luciole-git",
    "cockpit-file-sharing",
]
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


def resolve_cockpit(name):
    headers = {
        "User-Agent": "jiggol-rpm-builds",
        "Accept": "application/vnd.github+json",
    }
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token

    request = urllib.request.Request(
        "https://api.github.com/repos/45Drives/cockpit-file-sharing/releases/latest",
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        release = json.load(response)

    tag = release["tag_name"]
    version = tag.removeprefix("v")
    assert tag.startswith("v") and SEMVER.fullmatch(version)

    suffix = ".el9.src.rpm"
    asset = next(a for a in release["assets"] if a["name"].endswith(suffix))
    filename = asset["name"]
    assert filename.startswith(f"{name}-{version}-")

    url = asset["browser_download_url"]
    assert url == f"https://github.com/45Drives/{name}/releases/download/{tag}/{filename}"

    nvr = filename.removeprefix(name + "-").removesuffix(suffix) + ".1"

    return dict(package=name, version=version, nvr=nvr, url=url)


def resolve_snapshot(base, url):
    with tempfile.TemporaryDirectory() as directory:
        command = ["git", "clone", "--quiet", "--depth", "1", "--no-checkout"]
        if base != "foot":
            command += ["--branch", "main"]

        subprocess.run(command + [url, directory], check=True)
        sha = run("git", "-C", directory, "rev-parse", "HEAD")

        if base == "foot":
            source = run("git", "-C", directory, "show", "HEAD:meson.build")
            version = re.search(
                r"\bversion\s*:\s*'(\d+\.\d+\.\d+)'", source
            ).group(1)
        else:
            version = run("git", "-C", directory, "show", "HEAD:VERSION")

        timestamp = int(
            run("git", "-C", directory, "show", "-s", "--format=%ct", "HEAD")
        )
        stamp = datetime.datetime.fromtimestamp(
            timestamp, datetime.timezone.utc
        ).strftime("%Y%m%d%H%M%S")

    return version, sha, f"git{stamp}.{sha[:12]}"


def resolve_release(base, url):
    refs = {}
    for line in run("git", "ls-remote", "--tags", url).splitlines():
        sha, ref = line.split()
        refs[ref.removeprefix("refs/tags/")] = sha

    prefix = "" if base == "foot" else "v"
    tags = [
        tag
        for tag in refs
        if tag.startswith(prefix) and SEMVER.fullmatch(tag[len(prefix):])
    ]
    tag = max(tags, key=lambda value: tuple(map(int, value[len(prefix):].split("."))))

    return tag[len(prefix):], refs.get(tag + "^{}", refs[tag]), ""


def resolve(name):
    if name == "cockpit-file-sharing":
        return resolve_cockpit(name)

    base = name.removesuffix("-git")
    upstream = "https://codeberg.org/dnkl/" if base == "foot" else "https://github.com/noctalia-dev/"
    url = f"{upstream}{base}.git"

    if name.endswith("-git"):
        version, sha, snapshot = resolve_snapshot(base, url)
    else:
        version, sha, snapshot = resolve_release(base, url)

    assert SEMVER.fullmatch(version) and re.fullmatch(r"[a-f0-9]{40}", sha)

    spec = ROOT / "packages" / name / f"{name}.spec"
    nvr = query_spec(spec, version, snapshot)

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

    for name in PACKAGES:
        try:
            lock = resolve(name)
            path = ROOT / "packages" / name / "source.lock.json"
            path.write_text(json.dumps(lock, sort_keys=True, indent=2) + "\n")

            resolved.append(name)
            print(name, lock["nvr"], lock.get("revision", lock["url"]), flush=True)
        except Exception as exc:
            failed.append(name)
            print("Resolution failed:", name, str(exc), flush=True)

    # Keep old locks for failed packages, but never submit them in this run.
    report = {"resolved": resolved, "failed": failed}
    report_path.write_text(json.dumps(report) + "\n")
    print(f"Resolved {len(resolved)}/{len(PACKAGES)} packages", flush=True)


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
