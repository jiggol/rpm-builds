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
- `tests/`: regression tests for package-level failure isolation.

Successful or active builds for the same version and chroot are skipped by default. A manual forced rebuild can be requested when needed. Failed source discovery does not submit stale locks or block other packages. A failed package is reported after other submissions have been attempted. GitHub Actions reports submission results; the actual RPM build results are available on the [COPR build monitor](https://copr.fedorainfracloud.org/coprs/jiggol/favorites/monitor/).

The workflow uses the repository's `COPR_CONFIG` secret and GitHub's built-in token. Renew the COPR credentials before expiration. No binary RPMs are published as GitHub Releases.

## Adding and removing packages

Create `packages/<name>/<name>.spec` and `packages/<name>/package.json`.
For an ordinary stable Git release, the manifest only needs:

```json
{"upstream": "https://github.com/example/project.git"}
```

The SPEC must use the overridable `upstream_version` macro (and `snapshot`
for Git snapshots). The source archive is named `<source_name>-<version>.tar.gz`
with a matching top-level directory. `source_name` defaults to the package name
without a trailing `-git`. The workflow discovers manifests automatically
and generates `source.lock.json`; do not edit the lock manually.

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
