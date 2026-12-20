# RPM Builds

Unofficial RPM packaging for [jiggol/favorites on Fedora COPR](https://copr.fedorainfracloud.org/coprs/jiggol/favorites/). GitHub Actions resolves and pins upstream sources; COPR builds and distributes the RPMs.

## Packages

| Package | Stable | Git snapshot | Build targets |
| --- | --- | --- | --- |
| [Foot](https://codeberg.org/dnkl/foot) | `foot` | `foot-git` | Fedora |
| [Umbriel](https://github.com/noctalia-dev/umbriel) | `umbriel` | `umbriel-git` | Fedora |
| [Umbriel portal](https://github.com/noctalia-dev/xdg-desktop-portal-umbriel) | `xdg-desktop-portal-umbriel` | `xdg-desktop-portal-umbriel-git` | Fedora |
| [Noctalia](https://github.com/noctalia-dev/noctalia) | `noctalia` | `noctalia-git` | Fedora |
| [Luciole](https://github.com/noctalia-dev/luciole) | `luciole` | `luciole-git` | Fedora |
| [Cockpit File Sharing](https://github.com/45Drives/cockpit-file-sharing) | `cockpit-file-sharing` | — | EPEL 10 |

Current targets: Fedora 44, Fedora 45 and Rawhide (x86_64); EPEL 10 (x86_64) for Cockpit File Sharing only.

## Installation

```sh
sudo dnf copr enable jiggol/favorites
```

For example, on Fedora:

```sh
sudo dnf install umbriel noctalia foot luciole
```

Stable packages are recommended for regular use. Git variants track upstream development and may change configuration formats or dependencies. Use only one variant of each package. Log out of Umbriel before swapping variants, review the portal dependency change, and validate the configuration before starting the new session.

```sh
sudo dnf swap umbriel-git umbriel
umbriel config validate
```

On AlmaLinux 10, after enabling the COPR and required EPEL repositories:

```sh
sudo dnf install cockpit-file-sharing
```

## Build pipeline

- [Build workflow](.github/workflows/copr-scm.yml): runs on relevant changes to main, daily at 03:17 UTC (12:17 KST), or manually.
- `packages/<name>/`: package manifest (`package.json`), RPM spec, generated source lock and supporting files.
- `.copr/Makefile` and `scripts/`: source RPM preparation and COPR SCM build submission.
- `tests/`: regression tests for package-level failure isolation. Run `bash scripts/test-packaging.sh` to include these and package-local `test_*.py` tests.

Pull requests and relevant non-main pushes also run
`python3 scripts/resolve-sources.py --check-specs` offline against repository
manifests and standard SPECs. On Fedora install `rpm-build`, `redhat-rpm-config`
and `python3-rpm` for the checks and regression tests.

Successful or active builds for the same version and chroot are skipped by default. A manual forced rebuild can be requested when needed. If the same version fails to build three times in a chroot, it is no longer resubmitted automatically and the workflow reports the failure; fix the packaging (with a release bump) or run a manual forced rebuild. Failed source discovery or package SPEC validation does not submit stale locks or block other packages. The current NVR and release reset for a future upstream version are checked during each standard package's source resolution, without requiring an existing lock. A failed package is reported after other submissions have been attempted. GitHub Actions reports submission results; the actual RPM build results are available on the [COPR build monitor](https://copr.fedorainfracloud.org/coprs/jiggol/favorites/monitor/).

The workflow uses the repository's `COPR_CONFIG` secret and GitHub's built-in token. Renew the COPR credentials before expiration. No binary RPMs are published as GitHub Releases.

### RPM release numbering

Standard packages reject a lower version-release using RPM ordering.
The previous lock is retained and only that package is skipped. To roll back
a change, revert it upstream in a newer release or snapshot, or carry a
revert patch and bump the packaging revision on the current source.
If a lower version is necessary, review the downgrade and upgrade path
separately before changing policy. Do not edit generated locks.
Forced rebuilds do not bypass this check.

When the upstream version changes, standard packages start at release 1.
Git snapshots use caret notation in the version, for example
`umbriel-git 1.1.0^git20261217223814.66c1451e889d-3`: the part after `^`
identifies the snapshot commit, and RPM sorts it above the corresponding
stable release (`1.1.0-4`) but below the next upstream version. The release
is the packaging revision, starting at 1 for a new upstream version.
Existing versions retain their current revision to preserve upgrade paths.
Cockpit File Sharing follows the upstream SRPM release plus its downstream
suffix.

Stable packages here are a backup for when Fedora's official update is
delayed; they are not meant to take precedence over the official package.
The large releases of foot (102) and noctalia (101) are historical, and
resetting to release 1 on the next upstream version is intentional: while
the official package lags behind, the newer upstream version still wins,
and once Fedora catches up, its higher release takes over again.

For a packaging-only change, update the version-specific
`packaging_revision` in the SPEC and increment it for that version.
This is enforced: each lock records a hash of the package's packaging
files, and if they change while the resulting NVR stays the same, that
package fails resolution instead of being silently skipped as already
built. Cockpit File Sharing additionally locks the SHA256 of the
upstream SRPM and verifies it before adapting the SPEC.

When a shared build script changes the contents of an RPM, increment the
packaging revision of each affected package. The package hash covers local
files only, so shared script changes do not automatically trigger a rebuild.
The workflow pushes generated locks directly to `main`; branch protection
must permit that push for the workflow to publish locks.

## Adding and removing packages

### Quick start

1. Create a package directory under `packages/`:

   ```text
   packages/example/
   ├── package.json
   └── example.spec
   ```

2. Define the upstream source and build targets in `package.json`.
   For a stable Git release targeting Fedora:

   ```json
   {
     "source_type": "git",
     "upstream": "https://github.com/example/example.git",
     "targets": ["fedora-44-x86_64", "fedora-45-x86_64", "fedora-rawhide-x86_64"]
   }
   ```

   For EPEL 10, use `"targets": ["epel-10-x86_64"]` instead.
   The selected chroots must be enabled in the COPR project.
   For Git snapshots, set `"tracking": "snapshot"` and configure the
   version file or pattern as needed. Omitted settings use the defaults below.

3. Write the SPEC with the matching package name and overridable version macro:

   ```spec
   %{!?upstream_version:%global upstream_version 1.0.0}

   Name:           example
   Version:        %{upstream_version}
   Release:        1%{?dist}
   Source0:        example-%{version}.tar.gz
   ```

   This is only the version/source header; complete the remaining SPEC
   sections and dependencies for the package. Git snapshots also require
   an overridable `snapshot` macro, as in [umbriel-git](packages/umbriel-git/umbriel-git.spec).
   The source archive and its top-level directory use
   `<source_name>-<version>` (archive suffix `.tar.gz`).
   List local patches, signatures' keys and other additional files in
   `extra_sources` as needed.

4. Commit and push to `main`. The workflow discovers `packages/*/package.json`
   automatically, generates `source.lock.json` and submits missing COPR builds.
   Do not write the lock manually. Check the Actions run and COPR build monitor.

Use [umbriel](packages/umbriel/) for a standard release,
[umbriel-git](packages/umbriel-git/) for a snapshot,
[foot](packages/foot/) for a signed release archive, and
[cockpit-file-sharing](packages/cockpit-file-sharing/) for custom SRPM preparation.

**Do not modify shared scripts just to add or remove a package.**
Keep package-specific configuration, patches and hooks in its own directory.

Optional manifest settings:

| Key | Default / meaning |
| --- | --- |
| `source_type` | `git`; also `archive` (release tarball) or `custom` |
| `tracking` | `tag` (numeric X.Y.Z release); `snapshot` follows a branch |
| `tag_prefix` | `v` |
| `branch` | upstream default branch |
| `version_file` | `VERSION` for snapshots |
| `version_pattern` | optional regex with one capture group for the version |
| `source_name` | archive basename |
| `archive_url` | HTTPS release archive template, with `{base}` and `{version}` |
| `signature` | false; downloads a detached .sig for archive sources |
| `extra_sources` | filenames copied from the package directory to RPM SOURCES |
| `revision_macro` | optional SPEC macro containing pinned Git revision |
| `targets` | Fedora 44, 45 and Rawhide x86_64 |
| `enable_net` | false; COPR build network access |
| `dist` | unset; optional SRPM dist macro |

For a different source or preparation mechanism, use `source_type: custom`
in the JSON manifest and a package-local `hooks.py` implementing
`resolve(name, cfg)` (returns the source lock dictionary) and
`prepare(name, cfg, lock, topdir, output)` (prepares sources and the SPEC).
See Cockpit File Sharing for an example. Hooks are trusted repository code.
Additional packaging files belong in the package directory. Package-specific
regression tests can be placed in `test_*.py` in the same directory.

Delete the entire package directory to stop future submissions; this does not
delete existing COPR builds or RPMs. Update the README package table as needed.
No shared script edits are required for additions or removals.

These packages are unofficial and are not affiliated with their upstream projects.
