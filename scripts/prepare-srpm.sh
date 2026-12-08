#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
spec="$(realpath "$1")"
out="$(realpath -m "$2")"
package="$(basename "$spec" .spec)"
case "$package" in
  foot|foot-git|umbriel|umbriel-git|xdg-desktop-portal-umbriel|xdg-desktop-portal-umbriel-git|noctalia|noctalia-git|luciole|luciole-git|cockpit-file-sharing) ;;
  *) echo "Unsupported package $package" >&2; exit 1 ;;
esac
dir="$root/packages/$package"
test "$spec" = "$dir/$package.spec"
lock="$dir/source.lock.json"
test "$(jq -er .package "$lock")" = "$package"
version="$(jq -er .version "$lock")"
url="$(jq -er .url "$lock")"
nvr="$(jq -er .nvr "$lock")"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
topdir="$(mktemp -d)"
trap 'rm -rf "$topdir"' EXIT
mkdir -p "$out" "$topdir"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
if [[ "$package" == cockpit-file-sharing ]]; then
  [[ "$url" == "https://github.com/45Drives/cockpit-file-sharing/releases/download/v$version/"*".el9.src.rpm" ]]
  curl -fsSL --retry 3 -o "$topdir/upstream.src.rpm" "$url"
  test "$(rpm -qp --qf '%{VERSION}' "$topdir/upstream.src.rpm")" = "$version"
  rpm -ivh --define "_topdir $topdir" "$topdir/upstream.src.rpm"
  spec="$topdir/SPECS/$package.spec"
  test -f "$spec"
  python3 "$root/scripts/adapt-cockpit-spec.py" "$spec"
  actual="$(rpmspec --define 'dist %{nil}' -q --srpm --qf '%{VERSION}-%{RELEASE}' "$spec")"
  test "$actual" = "$nvr"
  rpmbuild -bs --nodeps --define 'dist .el10' --define "_topdir $topdir" "$spec"
else
  revision="$(jq -er .revision "$lock")"
  snapshot="$(jq -r .snapshot "$lock")"
  [[ "$revision" =~ ^[a-f0-9]{40}$ ]]
  base="${package%-git}"
  spec_out="$topdir/SPECS/$package.spec"
  sed -e "s/^%{!?upstream_version:%global upstream_version .*}$/%global upstream_version $version/" \
      -e "s/^%{!?snapshot:%global snapshot .*}$/%global snapshot $snapshot/" \
      "$spec" > "$spec_out"
  if [[ "$base" == luciole ]]; then
    sed -i "1i%global upstream_revision $revision" "$spec_out"
    cp "$dir/dev.noctalia.luciole.metainfo.xml" "$topdir/SOURCES/"
  fi
  test "$(rpmspec --define 'dist %{nil}' -q --srpm --qf '%{VERSION}-%{RELEASE}' "$spec_out")" = "$nvr"
  if [[ "$package" == foot ]]; then
    source_url="https://codeberg.org/dnkl/foot/releases/download/$version/foot-$version.tar.gz"
    curl -fsSL --retry 3 -o "$topdir/SOURCES/foot-$version.tar.gz" "$source_url"
    curl -fsSL --retry 3 -o "$topdir/SOURCES/foot-$version.tar.gz.sig" "$source_url.sig"
    cp "$dir/gpgkey-5BBD4992C116573F.asc" "$topdir/SOURCES/"
  else
    if [[ "$base" == foot ]]; then expected="https://codeberg.org/dnkl/foot.git"; else expected="https://github.com/noctalia-dev/$base.git"; fi
    test "$url" = "$expected"
    git init -q "$topdir/upstream"
    git -C "$topdir/upstream" fetch --quiet --depth 1 "$url" "$revision"
    test "$(git -C "$topdir/upstream" rev-parse FETCH_HEAD)" = "$revision"
    git -C "$topdir/upstream" archive --format=tar --prefix="$base-$version/" "$revision" \
        | gzip -n > "$topdir/SOURCES/$base-$version.tar.gz"
  fi
  if [[ "$base" == foot ]]; then
    cp "$dir/org.codeberg.dnkl.foot.metainfo.xml" "$topdir/SOURCES/"
  fi
  rpmbuild -bs --nodeps --define "_topdir $topdir" "$spec_out"
fi
cp "$topdir"/SRPMS/*.src.rpm "$out/"
