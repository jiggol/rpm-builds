%{!?upstream_version:%global upstream_version 5.8.0}
%{!?snapshot:%global snapshot git0.unknown}

Name:           noctalia-git
Version:        %{upstream_version}^%{snapshot}
# New upstream versions start at packaging revision 1.
%global packaging_revision 1
%if "%{upstream_version}" == "5.8.0"
%global packaging_revision 2
%endif
Release:        %{packaging_revision}%{?dist}
Summary:        A sleek, customizable desktop shell crafted for Wayland
License:        Apache-2.0 AND MIT AND BSD-3-Clause AND HPND-sell-variant AND LGPL-2.1-or-later
URL:            https://github.com/noctalia-dev/noctalia
Source0:        noctalia-%{upstream_version}.tar.gz

BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  meson >= 1.1
BuildRequires:  ninja-build
BuildRequires:  pkgconfig
BuildRequires:  pkgconfig(sdbus-c++)
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-protocols)
BuildRequires:  pkgconfig(wayland-egl)
BuildRequires:  pkgconfig(freetype2)
BuildRequires:  pkgconfig(fontconfig)
BuildRequires:  pkgconfig(cairo)
BuildRequires:  pkgconfig(cairo-ft)
BuildRequires:  pkgconfig(pango) >= 1.50
BuildRequires:  pkgconfig(pangocairo)
BuildRequires:  pkgconfig(pangoft2)
BuildRequires:  pkgconfig(harfbuzz)
BuildRequires:  pkgconfig(librsvg-2.0)
BuildRequires:  pkgconfig(xkbcommon)
BuildRequires:  pkgconfig(glib-2.0)
BuildRequires:  pkgconfig(gobject-2.0)
BuildRequires:  pkgconfig(gio-2.0)
BuildRequires:  pkgconfig(libsecret-1) >= 0.20
BuildRequires:  pkgconfig(libsodium) >= 1.0.18
BuildRequires:  pkgconfig(polkit-agent-1)
BuildRequires:  pkgconfig(polkit-gobject-1)
BuildRequires:  pkgconfig(libpipewire-0.3)
BuildRequires:  pkgconfig(wireplumber-0.5)
BuildRequires:  pkgconfig(libcurl)
BuildRequires:  pkgconfig(libqalculate)
BuildRequires:  pkgconfig(libxml-2.0)
BuildRequires:  pkgconfig(md4c)
BuildRequires:  pkgconfig(nlohmann_json)
BuildRequires:  pkgconfig(tomlplusplus)
BuildRequires:  pkgconfig(libical)
BuildRequires:  pkgconfig(egl)
BuildRequires:  pkgconfig(glesv2)
BuildRequires:  pkgconfig(libwebp)
BuildRequires:  pkgconfig(libwebpdemux)
BuildRequires:  pkgconfig(libjxl)
BuildRequires:  pkgconfig(libjxl_threads)
BuildRequires:  pkgconfig(sndfile)
BuildRequires:  pam-devel
BuildRequires:  stb_image_resize2-devel
BuildRequires:  stb_image_write-devel
BuildRequires:  jemalloc-devel

Requires:       git
Recommends:     pipewire
Recommends:     wireplumber
Recommends:     upower
Recommends:     power-profiles-daemon
Recommends:     ddcutil
Recommends:     libheif
Recommends:     dejavu-sans-fonts
Recommends:     sound-theme-freedesktop
Provides:       noctalia = %{version}-%{release}
Conflicts:      noctalia

%description
Unofficial Fedora Git snapshot of Noctalia.
This package replaces the distro's older noctalia RPM and includes all
runtime assets required by the Wayland desktop shell.

%prep
%autosetup -n noctalia-%{upstream_version}

%build
%meson --buildtype=release -Dtests=disabled -Dnative_optimizations=false -Dpam_service=login
%meson_build

%install
%meson_install
# Upstream PACKAGING.md: generate native shell completions explicitly.
install -d %{buildroot}%{_datadir}/bash-completion/completions \
           %{buildroot}%{_datadir}/zsh/site-functions \
           %{buildroot}%{_datadir}/fish/vendor_completions.d
%{buildroot}%{_bindir}/noctalia completions bash > %{buildroot}%{_datadir}/bash-completion/completions/noctalia
%{buildroot}%{_bindir}/noctalia completions zsh > %{buildroot}%{_datadir}/zsh/site-functions/_noctalia
%{buildroot}%{_bindir}/noctalia completions fish > %{buildroot}%{_datadir}/fish/vendor_completions.d/noctalia.fish

# Ship the license notices for the statically bundled libraries.
install -Dm0644 third_party/luau/LICENSE.txt %{buildroot}%{_defaultlicensedir}/%{name}/bundled/luau/LICENSE.txt
install -Dm0644 third_party/luau/lua_LICENSE.txt %{buildroot}%{_defaultlicensedir}/%{name}/bundled/luau/lua_LICENSE.txt
install -Dm0644 lib/third_party/wuffs/LICENSE-APACHE %{buildroot}%{_defaultlicensedir}/%{name}/bundled/wuffs/LICENSE-APACHE
install -Dm0644 lib/third_party/wuffs/LICENSE-MIT %{buildroot}%{_defaultlicensedir}/%{name}/bundled/wuffs/LICENSE-MIT

%files
%license LICENSE
%license %{_defaultlicensedir}/%{name}/bundled
%doc README.md
%{_bindir}/noctalia
%{_libexecdir}/noctalia/noctalia-pam-helper
%{_datadir}/noctalia/
%{_datadir}/applications/dev.noctalia.Noctalia.desktop
%{_datadir}/applications/dev.noctalia.Noctalia.Annotator.desktop
%{_datadir}/icons/hicolor/scalable/apps/noctalia.svg
%{_datadir}/bash-completion/completions/noctalia
%{_datadir}/zsh/site-functions/_noctalia
%{_datadir}/fish/vendor_completions.d/noctalia.fish
