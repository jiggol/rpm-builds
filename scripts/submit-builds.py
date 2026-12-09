#!/usr/bin/env python3
import json, os, pathlib, re, subprocess, sys, tempfile, urllib.parse, urllib.request
ROOT = pathlib.Path(__file__).resolve().parents[1]
OWNER, PROJECT = "jiggol", "favorites"
ACTIVE = {"pending", "starting", "running", "importing", "waiting", "forked"}
def api(endpoint, **params):
    url = "https://copr.fedorainfracloud.org/api_3/" + endpoint + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.load(response)
def normalize(v):
    return re.sub(r"\.(?:fc\d+|el\d+(?:_\d+)?)$", "", v or "")
def missing_targets(name, lock, targets, force):
    remaining = set(targets)
    offset = 0
    while remaining:
        items = api("build/list", ownername=OWNER, projectname=PROJECT,
                    packagename=name, limit=100, offset=offset)["items"]
        for build in items:
            source = build.get("source_package") or {}
            if normalize(source.get("version")) != lock["nvr"]:
                continue
            chroots = build.get("chroots") or []
            for target in remaining.intersection(chroots):
                if isinstance(chroots, dict):
                    state = chroots[target]
                    if isinstance(state, dict):
                        state = state.get("state")
                else:
                    state = None
                if not isinstance(state, str):
                    if len(chroots) == 1:
                        state = build["state"]
                    else:
                        state = api("build-chroot", build_id=build["id"],
                                    chrootname=target)["state"]
                if state in ACTIVE or (state == "succeeded" and not force):
                    remaining.remove(target)
        if len(items) < 100:
            break
        offset += len(items)
    return [target for target in targets if target in remaining]
def main(report_path):
    report = json.loads(report_path.read_text())
    resolved = report["resolved"]
    resolution_errors = report["failed"]
    if not resolved:
        raise SystemExit("No packages resolved: " + ", ".join(resolution_errors))
    ref = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    force = os.getenv("FORCE_REBUILD", "false").lower() == "true"
    errors = []
    with tempfile.TemporaryDirectory() as d:
        config = pathlib.Path(d) / "copr"
        config.write_text(os.environ.pop("COPR_CONFIG"))
        config.chmod(0o600)
        for name in sorted(resolved):
            try:
                p = ROOT / "packages" / name / "source.lock.json"
                lock = json.loads(p.read_text())
                if lock["package"] != name:
                    raise ValueError("Package name mismatch in lock")
                targets = (["alma+epel-10-x86_64_v2"] if name == "cockpit-file-sharing"
                           else ["fedora-44-x86_64", "fedora-45-x86_64", "fedora-rawhide-x86_64"])
                selected = missing_targets(name, lock, targets, force)
                if not selected:
                    print(name, lock["nvr"], "already built or queued", flush=True)
                    continue
                args = ["copr-cli", "--config", str(config), "buildscm",
                        "--clone-url", "https://github.com/jiggol/rpm-builds.git",
                        "--commit", ref, "--subdir", "packages/" + name,
                        "--spec", name + ".spec", "--method", "make_srpm", "--nowait"]
                if name == "cockpit-file-sharing":
                    args += ["--enable-net", "on"]
                for target in selected:
                    args += ["--chroot", target]
                print("Submitting", name, lock["nvr"], selected, flush=True)
                subprocess.run(args + [OWNER + "/" + PROJECT], check=True)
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
