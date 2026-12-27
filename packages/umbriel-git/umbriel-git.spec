%{!?upstream_version:%global upstream_version 1.1.0}
%{!?snapshot:%global snapshot git0.unknown}

Name:           umbriel-git
Version:        %{upstream_version}^%{snapshot}
# New upstream versions start at packaging revision 1.
%global packaging_revision 1
%if "%{upstream_version}" == "1.1.0"
%global packaging_revision 4
%endif
Release:        %{packaging_revision}%{?dist}
Summary:        Git development snapshot of umbriel
License:        MIT
URL:            https://github.com/noctalia-dev/umbriel
Source0:        umbriel-%{upstream_version}.tar.gz

BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  meson >= 1.3
BuildRequires:  ninja-build
BuildRequires:  pkgconfig
BuildRequires:  pkgconfig(wayland-scanner)
BuildRequires:  pkgconfig(wayland-server) >= 1.24
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-protocols) >= 1.47
BuildRequires:  pkgconfig(wlroots-0.20) >= 0.20.1
BuildRequires:  pkgconfig(wlroots-0.20) < 0.21
BuildRequires:  pkgconfig(xkbcommon) >= 1.10.0
BuildRequires:  pkgconfig(libinput) >= 1.29
BuildRequires:  pkgconfig(libeis-1.0) >= 1.3
BuildRequires:  pkgconfig(pixman-1) >= 0.43
BuildRequires:  pkgconfig(tomlplusplus)
BuildRequires:  pkgconfig(nlohmann_json)
BuildRequires:  pkgconfig(cairo)
BuildRequires:  pkgconfig(pangocairo)
BuildRequires:  pkgconfig(libdrm) >= 2.4.129
BuildRequires:  pkgconfig(libdisplay-info) >= 0.3
BuildRequires:  pkgconfig(libudev)
BuildRequires:  pkgconfig(xcb)
BuildRequires:  pkgconfig(xcb-icccm)
BuildRequires:  pkgconfig(xcb-ewmh)
BuildRequires:  pkgconfig(xcb-shape)
BuildRequires:  pkgconfig(xcb-randr)
BuildRequires:  pkgconfig(egl)
BuildRequires:  pkgconfig(glesv2)
BuildRequires:  pkgconfig(gbm)
BuildRequires:  pkgconfig(lcms2)
BuildRequires:  pkgconfig(jemalloc)
BuildRequires:  systemd-rpm-macros

Requires:       xorg-x11-server-Xwayland
Recommends:     systemd >= 254
# Upstream loads libsystemd dynamically for the optional localed keymap.
Recommends:     systemd-libs >= 243
Recommends:     dejavu-sans-fonts
Requires:       xdg-desktop-portal-umbriel-git
Provides:       umbriel = %{version}-%{release}
Conflicts:      umbriel
Conflicts:      umbriel-nightly

%description
Unofficial RPM of the Umbriel Wayland compositor,
built from a pinned upstream main commit for Fedora. The matching
Umbriel portal backend is a separate RPM.

%prep
%autosetup -n umbriel-%{upstream_version}

%build
%meson --buildtype=release -Dtests=disabled -Dharness=disabled -Dinit=systemd
%meson_build

%install
%meson_install
# Generate shell completions from the built native binary, per upstream PACKAGING.md.
install -d %{buildroot}%{_datadir}/bash-completion/completions \
           %{buildroot}%{_datadir}/zsh/site-functions \
           %{buildroot}%{_datadir}/fish/vendor_completions.d
%{buildroot}%{_bindir}/umbriel completions bash > %{buildroot}%{_datadir}/bash-completion/completions/umbriel
%{buildroot}%{_bindir}/umbriel completions zsh > %{buildroot}%{_datadir}/zsh/site-functions/_umbriel
%{buildroot}%{_bindir}/umbriel completions fish > %{buildroot}%{_datadir}/fish/vendor_completions.d/umbriel.fish

%post
%systemd_user_post umbriel.service umbriel-session.target umbriel-shutdown.target

%preun
%systemd_user_preun umbriel.service umbriel-session.target umbriel-shutdown.target

%files
%license LICENSE
%doc README.md
%{_bindir}/umbriel
%{_bindir}/start-umbriel
%{_bindir}/start-umbriel-desktop
%{_datadir}/umbriel/
%{_datadir}/wayland-sessions/umbriel.desktop
%{_userunitdir}/umbriel.service
%{_userunitdir}/umbriel-session.target
%{_userunitdir}/umbriel-shutdown.target
%{_datadir}/bash-completion/completions/umbriel
%{_datadir}/zsh/site-functions/_umbriel
%{_datadir}/fish/vendor_completions.d/umbriel.fish
