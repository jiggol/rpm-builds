"""Adapt the upstream Cockpit File Sharing RPM spec for EL10."""

import hashlib
import json
import os
import re
import subprocess
import urllib.request


BUILD_DEPENDENCIES = (
    "BuildRequires: make, git, curl, ca-certificates, nodejs, npm, jq, "
    "moreutils, python3, gcc, gcc-c++, tar, gzip\n"
)
NODE_PATH = 'export PATH="$PWD/.copr-node/bin:$PATH"\n'
# Pin the bootstrap tool so a new Corepack release cannot change the
# build overnight; Yarn itself is already pinned below.
COREPACK_VERSION = "0.36.0"
YARN_BOOTSTRAP = (
    NODE_PATH
    + f'npm install --global --prefix "$PWD/.copr-node" --force corepack@{COREPACK_VERSION}\n'
    + 'corepack enable --install-directory "$PWD/.copr-node/bin"\n'
    + "corepack prepare yarn@4.6.0 --activate\n"
)


def adapt_spec(spec):
    # Preserve the EL10 build/UI identifier and downstream release suffix.
    assert "OS_PACKAGE_RELEASE=el9" in spec
    spec = spec.replace("OS_PACKAGE_RELEASE=el9", "OS_PACKAGE_RELEASE=el10")

    spec, count = re.subn(
        r"(?m)^(Release:[ \t]*)(\d+)(%\{\?dist\})[ \t]*$",
        r"\g<1>\g<2>.1\g<3>",
        spec,
        count=1,
    )
    assert count == 1, "Unexpected upstream release format"

    spec, count = re.subn(
        r"(?m)^%description\b",
        lambda match: BUILD_DEPENDENCIES + "\n" + match.group(),
        spec,
        count=1,
    )
    assert count == 1, "Missing %description section"

    # Bootstrap Yarn during build and reuse it during installation.
    spec, count = re.subn(
        r"(?m)^%build[ \t]*$",
        lambda match: match.group() + "\n" + YARN_BOOTSTRAP,
        spec,
        count=1,
    )
    assert count == 1, "Missing %build section"

    return re.sub(
        r"(?m)^%install[ \t]*$",
        lambda match: match.group() + "\n" + NODE_PATH,
        spec,
        count=1,
    )

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def resolve(name, cfg):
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

    # Lock the exact SRPM bytes, not just its URL: a replaced asset under
    # the same URL must not silently change what gets built.
    digest = asset.get("digest") or ""
    if digest.startswith("sha256:"):
        sha256 = digest.removeprefix("sha256:")
    else:
        request = urllib.request.Request(
            url, headers={"User-Agent": "jiggol-rpm-builds"}
        )
        hasher = hashlib.sha256()
        with urllib.request.urlopen(request, timeout=300) as response:
            for chunk in iter(lambda: response.read(1024 * 1024), b""):
                hasher.update(chunk)
        sha256 = hasher.hexdigest()
    assert re.fullmatch(r"[a-f0-9]{64}", sha256)

    return dict(package=name, version=version, nvr=nvr, url=url, sha256=sha256)


def prepare(name, cfg, lock, topdir, output):
    version, url = lock["version"], lock["url"]
    prefix = f"https://github.com/45Drives/cockpit-file-sharing/releases/download/v{version}/"
    if not url.startswith(prefix) or not url.endswith(".el9.src.rpm"):
        raise ValueError("Invalid upstream SRPM URL")
    upstream = topdir / "upstream.src.rpm"
    subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(upstream), url], check=True)
    expected = lock.get("sha256")
    if not expected:
        raise ValueError("Missing locked SHA256 for upstream SRPM; rerun source resolution")
    hasher = hashlib.sha256()
    with upstream.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    if hasher.hexdigest() != expected:
        raise ValueError("Upstream SRPM SHA256 does not match lock")
    actual = subprocess.check_output(["rpm", "-qp", "--qf", "%{VERSION}", str(upstream)], text=True).strip()
    if actual != version:
        raise ValueError("Upstream SRPM version mismatch")
    subprocess.run(["rpm", "-ivh", "--define", f"_topdir {topdir}", str(upstream)], check=True)
    output.write_text(adapt_spec(output.read_text()))
