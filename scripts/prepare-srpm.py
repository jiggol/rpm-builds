#!/usr/bin/env python3
"""Prepare a source RPM using the selected package's manifest and pinned lock."""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from package_config import ROOT, load_package, load_hooks, validate_lock


def run(*args):
    subprocess.run(args, check=True)


def query(*args):
    return subprocess.check_output(args, text=True).strip()


def download(url, path):
    run("curl", "-fsSL", "--retry", "3", "-o", str(path), url)


def prepare_spec(spec, output, cfg, lock):
    content = spec.read_text()
    macros = {"upstream_version": lock["version"]}
    if cfg["tracking"] == "snapshot":
        macros["snapshot"] = lock["snapshot"]
    for name, value in macros.items():
        pattern = rf"(?m)^%\{{!\?{name}:%global {name} [^}}]+\}}$"
        content, count = re.subn(pattern, f"%global {name} {value}", content)
        if count != 1:
            raise ValueError(f"Missing or duplicate {name} macro")
    if cfg["revision_macro"]:
        content = f"%global {cfg['revision_macro']} {lock['revision']}\n" + content
    output.write_text(content)


def prepare_sources(directory, topdir, cfg, lock):
    sources = topdir / "SOURCES"
    base, version = cfg["source_name"], lock["version"]
    archive = sources / f"{base}-{version}.tar.gz"
    if cfg["source_type"] == "archive":
        url = cfg["archive_url"].format(base=base, version=version)
        download(url, archive)
        if cfg["signature"]:
            download(url + ".sig", pathlib.Path(str(archive) + ".sig"))
    else:
        upstream = topdir / "upstream"
        run("git", "init", "-q", str(upstream))
        run("git", "-C", str(upstream), "fetch", "--quiet", "--depth", "1", lock["url"], lock["revision"])
        if query("git", "-C", str(upstream), "rev-parse", "FETCH_HEAD") != lock["revision"]:
            raise ValueError("Fetched revision does not match lock")
        # Keep the same deterministic gzip -n archive format.
        tar = topdir / "source.tar"
        run("git", "-C", str(upstream), "archive", "--format=tar",
            f"--prefix={base}-{version}/", "-o", str(tar), lock["revision"])
        with tar.open("rb") as src, archive.open("wb") as dst:
            subprocess.run(["gzip", "-n"], stdin=src, stdout=dst, check=True)
        tar.unlink()
    for filename in cfg["extra_sources"]:
        shutil.copy2(directory / filename, sources / filename)


def main(spec, out):
    spec = spec.resolve()
    name = spec.stem
    directory = ROOT / "packages" / name
    if spec != directory / f"{name}.spec":
        raise ValueError("Unexpected SPEC path")
    cfg = load_package(name, ROOT)
    lock = json.loads((directory / "source.lock.json").read_text())
    validate_lock(name, cfg, lock)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        topdir = pathlib.Path(temp)
        for sub in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
            (topdir / sub).mkdir()
        output = topdir / "SPECS" / spec.name
        if cfg["source_type"] == "custom":
            load_hooks(directory).prepare(name, cfg, lock, topdir, output)
        else:
            prepare_spec(spec, output, cfg, lock)
        actual = query("rpmspec", "--define", "dist %{nil}", "-q", "--srpm",
                       "--qf", "%{VERSION}-%{RELEASE}", str(output))
        if actual != lock["nvr"]:
            raise ValueError(f"SPEC NVR {actual} does not match lock {lock['nvr']}")
        if cfg["source_type"] != "custom":
            prepare_sources(directory, topdir, cfg, lock)
        args = ["rpmbuild", "-bs", "--nodeps", "--define", f"_topdir {topdir}"]
        if cfg["dist"]:
            args += ["--define", "dist " + cfg["dist"]]
        run(*args, str(output))
        rpms = list((topdir / "SRPMS").glob("*.src.rpm"))
        if not rpms:
            raise ValueError("No source RPM generated")
        for rpm in rpms:
            shutil.copy2(rpm, out / rpm.name)


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))
