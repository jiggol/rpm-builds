#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
spec="$(realpath "$1")"
out="$(realpath -m "$2")"
package="$(basename "$spec" .spec)"
dir="$root/packages/$package"
lock="$dir/source.lock.json"

# Validate the package and its pinned source metadata.
test "$spec" = "$dir/$package.spec"
test -f "$spec"
test -f "$lock"
test "$(jq -er .package "$lock")" = "$package"

version="$(jq -er .version "$lock")"
url="$(jq -er .url "$lock")"
nvr="$(jq -er .nvr "$lock")"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]

# Prepare an isolated RPM build tree.
topdir="$(mktemp -d)"
trap 'rm -rf "$topdir"' EXIT

sources="$topdir/SOURCES"
spec_out="$topdir/SPECS/$package.spec"
build_args=(--nodeps --define "_topdir $topdir")

mkdir -p "$out" "$topdir"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}

prepare_cockpit_spec() {
  local upstream="$topdir/upstream.src.rpm"

  [[ "$url" == "https://github.com/45Drives/cockpit-file-sharing/releases/download/v$version/"*".el9.src.rpm" ]]
  curl -fsSL --retry 3 -o "$upstream" "$url"
  test "$(rpm -qp --qf '%{VERSION}' "$upstream")" = "$version"

  rpm -ivh --define "_topdir $topdir" "$upstream"
  test -f "$spec_out"
  python3 "$root/scripts/adapt-cockpit-spec.py" "$spec_out"
}

prepare_git_spec() {
  sed -e "s/^%{!?upstream_version:%global upstream_version .*}$/%global upstream_version $version/" \
      -e "s/^%{!?snapshot:%global snapshot .*}$/%global snapshot $snapshot/" \
      "$spec" > "$spec_out"

  if [[ "$base" == luciole ]]; then
    sed -i "1i%global upstream_revision $revision" "$spec_out"
    cp "$dir/dev.noctalia.luciole.metainfo.xml" "$sources/"
  fi
}

prepare_git_sources() {
  local expected upstream="$topdir/upstream"
  local archive="$sources/$base-$version.tar.gz"

  if [[ "$package" == foot ]]; then
    local source_url="https://codeberg.org/dnkl/foot/releases/download/$version/foot-$version.tar.gz"

    curl -fsSL --retry 3 -o "$archive" "$source_url"
    curl -fsSL --retry 3 -o "$archive.sig" "$source_url.sig"
    cp "$dir/gpgkey-5BBD4992C116573F.asc" "$sources/"
  else
    if [[ "$base" == foot ]]; then
      expected="https://codeberg.org/dnkl/foot.git"
    else
      expected="https://github.com/noctalia-dev/$base.git"
    fi

    test "$url" = "$expected"
    git init -q "$upstream"
    git -C "$upstream" fetch --quiet --depth 1 "$url" "$revision"
    test "$(git -C "$upstream" rev-parse FETCH_HEAD)" = "$revision"

    git -C "$upstream" archive --format=tar --prefix="$base-$version/" "$revision" \
      | gzip -n > "$archive"
  fi

  if [[ "$base" == foot ]]; then
    cp "$dir/org.codeberg.dnkl.foot.metainfo.xml" "$sources/"
  fi
}

# Prepare the SPEC and select the build options.
if [[ "$package" == cockpit-file-sharing ]]; then
  prepare_cockpit_spec
  build_args+=(--define 'dist .el10')
else
  revision="$(jq -er .revision "$lock")"
  snapshot="$(jq -r .snapshot "$lock")"
  [[ "$revision" =~ ^[a-f0-9]{40}$ ]]

  base="${package%-git}"
  prepare_git_spec
fi

# Verify the SPEC version before preparing sources and building the SRPM.
actual="$(rpmspec --define 'dist %{nil}' -q --srpm --qf '%{VERSION}-%{RELEASE}' "$spec_out")"
test "$actual" = "$nvr"

if [[ "$package" != cockpit-file-sharing ]]; then
  prepare_git_sources
fi

rpmbuild -bs "${build_args[@]}" "$spec_out"
cp "$topdir"/SRPMS/*.src.rpm "$out/"
