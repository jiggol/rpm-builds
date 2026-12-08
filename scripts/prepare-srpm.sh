#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
spec="$(realpath "$1")"
out="$(realpath -m "$2")"
case "$spec" in
    "$root/packages/foot/foot.spec") ;;
    *) echo "Unsupported pilot spec: $spec" >&2; exit 1 ;;
esac
version="$(rpmspec -q --srpm --qf '%{VERSION}' "$spec")"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
topdir="$(mktemp -d)"
trap 'rm -rf "$topdir"' EXIT
mkdir -p "$out" "$topdir"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
base="https://codeberg.org/dnkl/foot/releases/download/$version/foot-$version.tar.gz"
curl --fail --location --retry 3 --output "$topdir/SOURCES/foot-$version.tar.gz" "$base"
curl --fail --location --retry 3 --output "$topdir/SOURCES/foot-$version.tar.gz.sig" "$base.sig"
cp "$root/packages/foot/gpgkey-5BBD4992C116573F.asc" "$root/packages/foot/org.codeberg.dnkl.foot.metainfo.xml" "$topdir/SOURCES/"
cp "$spec" "$topdir/SPECS/foot.spec"
rpmbuild -bs --nodeps --define "_topdir $topdir" "$topdir/SPECS/foot.spec"
cp "$topdir"/SRPMS/*.src.rpm "$out/"
