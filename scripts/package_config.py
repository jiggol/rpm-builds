"""Discover package manifests and validate shared packaging settings."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
FEDORA_TARGETS = ["fedora-44-x86_64", "fedora-45-x86_64", "fedora-rawhide-x86_64"]
DEFAULTS = {
    "source_type": "git",
    "tracking": "tag",
    "tag_prefix": "v",
    "branch": None,
    "version_file": "VERSION",
    "version_pattern": None,
    "targets": FEDORA_TARGETS,
    "enable_net": False,
    "extra_sources": [],
    "revision_macro": None,
    "dist": None,
}
OPTIONAL = {"upstream", "source_name", "archive_url", "signature"}


def discover_packages(root=ROOT):
    return sorted(p.parent.name for p in (root / "packages").glob("*/package.json"))


def valid_name(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", value)


def https_url(value):
    if not isinstance(value, str):
        return False
    parsed = urlsplit(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password


def load_package(name, root=ROOT):
    if not valid_name(name):
        raise ValueError("Invalid package name")
    directory = root / "packages" / name
    raw = json.loads((directory / "package.json").read_text())
    if not isinstance(raw, dict) or raw.keys() - DEFAULTS.keys() - OPTIONAL:
        raise ValueError("Unknown package settings")
    cfg = {**DEFAULTS, **raw}
    cfg.setdefault("source_name", name.removesuffix("-git"))
    cfg.setdefault("signature", False)
    if not valid_name(cfg["source_name"]):
        raise ValueError("Invalid source name")
    if cfg["source_type"] not in ("git", "archive", "custom"):
        raise ValueError("Invalid source type")
    if cfg["tracking"] not in ("tag", "snapshot"):
        raise ValueError("Invalid version tracking")
    if not isinstance(cfg["tag_prefix"], str):
        raise ValueError("Invalid tag prefix")
    for key in ("branch", "version_file", "version_pattern", "revision_macro", "dist"):
        if cfg[key] is not None and not isinstance(cfg[key], str):
            raise ValueError(f"Invalid {key}")
    if cfg["revision_macro"] and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", cfg["revision_macro"]):
        raise ValueError("Invalid revision macro")
    if cfg["dist"] and not re.fullmatch(r"\.[A-Za-z0-9_]+", cfg["dist"]):
        raise ValueError("Invalid dist macro")
    if cfg["source_type"] != "custom" and not https_url(cfg.get("upstream")):
        raise ValueError("Expected HTTPS upstream URL")
    if cfg["source_type"] == "archive":
        if cfg["tracking"] != "tag" or not https_url(cfg.get("archive_url")):
            raise ValueError("Archive sources require a release tag and HTTPS archive URL")
    if not isinstance(cfg["targets"], list) or not cfg["targets"] or not all(
        isinstance(t, str) and re.fullmatch(r"[A-Za-z0-9_+.-]+", t) for t in cfg["targets"]
    ) or len(set(cfg["targets"])) != len(cfg["targets"]):
        raise ValueError("Invalid build targets")
    if not isinstance(cfg["enable_net"], bool) or not isinstance(cfg["signature"], bool):
        raise ValueError("Invalid boolean setting")
    if not isinstance(cfg["extra_sources"], list) or not all(valid_name(f) for f in cfg["extra_sources"]):
        raise ValueError("Invalid extra source filename")
    if not (directory / f"{name}.spec").is_file():
        raise ValueError("Missing package SPEC")
    for filename in cfg["extra_sources"]:
        if not (directory / filename).is_file():
            raise ValueError(f"Missing extra source: {filename}")
    if cfg["source_type"] == "custom" and not (directory / "hooks.py").is_file():
        raise ValueError("Missing custom source hooks")
    return cfg


def packaging_hash(name, root=ROOT):
    """Hash the package-local files that affect the built RPM.

    The lock itself and package tests are excluded.  Build targets are also
    excluded from package.json: adding a chroot does not change the RPM
    contents and must not require a release bump.
    """
    directory = root / "packages" / name
    digest = hashlib.sha256()
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.name == "source.lock.json":
            continue
        if path.name.startswith("test_") and path.suffix == ".py":
            continue
        if path.name == "package.json":
            raw = json.loads(path.read_text())
            raw.pop("targets", None)
            content = json.dumps(raw, sort_keys=True).encode()
        else:
            content = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + content + b"\0")
    return digest.hexdigest()


def load_hooks(directory):
    spec = importlib.util.spec_from_file_location("package_hooks", directory / "hooks.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_lock(name, cfg, lock):
    if lock.get("package") != name or not re.fullmatch(r"\d+\.\d+\.\d+", lock.get("version", "")):
        raise ValueError("Invalid locked package/version")
    if not isinstance(lock.get("nvr"), str) or not lock["nvr"] or not https_url(lock.get("url")):
        raise ValueError("Invalid locked NVR or URL")
    for key in ("packaging_hash", "sha256"):
        if key in lock and not re.fullmatch(r"[a-f0-9]{64}", lock.get(key, "")):
            raise ValueError(f"Invalid locked {key}")
    if cfg["source_type"] != "custom":
        if lock["url"] != cfg["upstream"] or not re.fullmatch(r"[a-f0-9]{40}", lock.get("revision", "")):
            raise ValueError("Invalid locked Git source")
        snapshot = lock.get("snapshot", "")
        if cfg["tracking"] == "snapshot":
            if not re.fullmatch(r"git\d{14}\.[a-f0-9]{12}", snapshot):
                raise ValueError("Invalid locked snapshot")
            # Caret notation: post-release snapshot, e.g.
            # 1.1.0^git20261217223814.66c1451e889d-3.  The lock's version
            # field stays the plain upstream version.
            if not re.fullmatch(
                re.escape(lock["version"]) + r"\^" + re.escape(snapshot) + r"-\d+",
                lock["nvr"],
            ):
                raise ValueError("Invalid locked snapshot NVR")
        elif snapshot:
            raise ValueError("Unexpected snapshot for release")
        elif not re.fullmatch(re.escape(lock["version"]) + r"-\d+(?:\.\d+)?", lock["nvr"]):
            raise ValueError("Invalid locked release NVR")
