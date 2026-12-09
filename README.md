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
| [Cockpit File Sharing](https://github.com/45Drives/cockpit-file-sharing) | `cockpit-file-sharing` | — | AlmaLinux + EPEL 10 |

Current targets: Fedora 44, Fedora 45 and Rawhide (x86_64); AlmaLinux + EPEL 10 (x86_64_v2) for Cockpit File Sharing only.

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
- `packages/<name>/`: RPM spec, source lock and supporting packaging files.
- `.copr/Makefile` and `scripts/`: source RPM preparation and COPR SCM build submission.
- `tests/`: regression tests for package-level failure isolation.

Successful or active builds for the same version and chroot are skipped by default. A manual forced rebuild can be requested when needed. Failed source discovery does not submit stale locks or block other packages. A failed package is reported after other submissions have been attempted. GitHub Actions reports submission results; the actual RPM build results are available on the [COPR build monitor](https://copr.fedorainfracloud.org/coprs/jiggol/favorites/monitor/).

The workflow uses the repository's `COPR_CONFIG` secret and GitHub's built-in token. Renew the COPR credentials before expiration. No binary RPMs are published as GitHub Releases.

These packages are unofficial and are not affiliated with their upstream projects.
