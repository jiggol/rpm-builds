#!/usr/bin/env python3
"""Resolve upstream sources and lock them to a packaging commit."""
import datetime, json, os, pathlib, re, subprocess, sys, tempfile, urllib.request
ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGES = ["foot", "foot-git", "umbriel", "umbriel-git",
            "xdg-desktop-portal-umbriel", "xdg-desktop-portal-umbriel-git",
            "noctalia", "noctalia-git", "luciole", "luciole-git", "cockpit-file-sharing"]
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
def run(*args):
    return subprocess.check_output(args, text=True).strip()
def query_spec(spec, version, snapshot):
    s = spec.read_text()
    s, n = re.subn(r"(?m)^%\{!\?upstream_version:%global upstream_version [^}]+\}$",
                      "%global upstream_version " + version, s)
    assert n == 1, spec
    if snapshot:
        s, n = re.subn(r"(?m)^%\{!\?snapshot:%global snapshot [^}]+\}$",
                          "%global snapshot " + snapshot, s)
        assert n == 1, spec
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / spec.name
        p.write_text(s)
        return run("rpmspec", "--define", "dist %{nil}", "-q", "--srpm",
                   "--qf", "%{VERSION}-%{RELEASE}", str(p))
def resolve(name):
    base = name.removesuffix("-git")
    if name == "cockpit-file-sharing":
        headers = {"User-Agent": "jiggol-rpm-builds", "Accept": "application/vnd.github+json"}
        token = os.getenv("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(
            "https://api.github.com/repos/45Drives/cockpit-file-sharing/releases/latest",
            headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            release = json.load(response)
        tag = release["tag_name"]
        assert tag.startswith("v") and SEMVER.fullmatch(tag[1:])
        asset = next(a for a in release["assets"] if a["name"].endswith(".el9.src.rpm"))
        assert asset["name"].startswith(name + "-" + tag[1:] + "-")
        url = asset["browser_download_url"]
        assert url == f"https://github.com/45Drives/{name}/releases/download/{tag}/{asset['name']}"
        nvr = asset["name"][len(name)+1:-len(".el9.src.rpm")] + ".1"
        return dict(package=name, version=tag[1:], nvr=nvr, url=url)
    url = ("https://codeberg.org/dnkl/" if base == "foot" else
           "https://github.com/noctalia-dev/") + base + ".git"
    snapshot = ""
    if name.endswith("-git"):
        with tempfile.TemporaryDirectory() as d:
            cmd = ["git", "clone", "--quiet", "--depth", "1", "--no-checkout"]
            if base != "foot":
                cmd += ["--branch", "main"]
            subprocess.run(cmd + [url, d], check=True)
            sha = run("git", "-C", d, "rev-parse", "HEAD")
            if base == "foot":
                source = run("git", "-C", d, "show", "HEAD:meson.build")
                version = re.search(r"\bversion\s*:\s*'(\d+\.\d+\.\d+)'", source).group(1)
            else:
                version = run("git", "-C", d, "show", "HEAD:VERSION")
            stamp = datetime.datetime.fromtimestamp(
                int(run("git", "-C", d, "show", "-s", "--format=%ct", "HEAD")),
                datetime.timezone.utc).strftime("%Y%m%d%H%M%S")
        snapshot = "git" + stamp + "." + sha[:12]
    else:
        refs = {}
        for line in run("git", "ls-remote", "--tags", url).splitlines():
            sha, ref = line.split()
            refs[ref.removeprefix("refs/tags/")] = sha
        prefix = "" if base == "foot" else "v"
        tags = [tag for tag in refs if tag.startswith(prefix)
                and SEMVER.fullmatch(tag[len(prefix):])]
        tag = max(tags, key=lambda t: tuple(map(int, t[len(prefix):].split("."))))
        version = tag[len(prefix):]
        sha = refs.get(tag + "^{}", refs[tag])
    assert SEMVER.fullmatch(version) and re.fullmatch(r"[a-f0-9]{40}", sha)
    nvr = query_spec(ROOT / "packages" / name / (name + ".spec"), version, snapshot)
    return dict(package=name, version=version, revision=sha, snapshot=snapshot,
                nvr=nvr, url=url)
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
    # Only this run's successful resolutions may be submitted. Keep old locks
    # for failed packages in Git, but never build from them in this run.
    report_path.write_text(json.dumps({"resolved": resolved, "failed": failed}) + "\n")
    print(f"Resolved {len(resolved)}/{len(PACKAGES)} packages", flush=True)
if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
