%{!?upstream_version:%global upstream_version 1.1.0}
%{!?snapshot:%global snapshot git0.unknown}

Name:           xdg-desktop-portal-umbriel-git
Version:        %{upstream_version}^%{snapshot}
# New upstream versions start at packaging revision 1.
%global packaging_revision 1
%if "%{upstream_version}" == "1.1.0"
%global packaging_revision 1
%endif
Release:        %{packaging_revision}%{?dist}
Summary:        Git development snapshot of xdg-desktop-portal-umbriel
License:        MIT
URL:            https://github.com/noctalia-dev/xdg-desktop-portal-umbriel
Source0:        xdg-desktop-portal-umbriel-%{upstream_version}.tar.gz

BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  meson >= 1.3
BuildRequires:  ninja-build
BuildRequires:  pkgconfig
BuildRequires:  pkgconfig(wayland-scanner)
BuildRequires:  pkgconfig(sdbus-c++) >= 2.0
BuildRequires:  pkgconfig(libpipewire-0.3)
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-protocols) >= 1.39
BuildRequires:  pkgconfig(libdrm)
BuildRequires:  pkgconfig(gbm)
BuildRequires:  pkgconfig(cairo)
BuildRequires:  pkgconfig(tomlplusplus)
BuildRequires:  pkgconfig(nlohmann_json)
BuildRequires:  pkgconfig(egl)
BuildRequires:  pkgconfig(glesv2)
BuildRequires:  pkgconfig(cairo-ft)
BuildRequires:  pkgconfig(pango) >= 1.50
BuildRequires:  pkgconfig(pangocairo)
BuildRequires:  pkgconfig(xkbcommon)
BuildRequires:  pkgconfig(freetype2)
BuildRequires:  pkgconfig(fontconfig)
BuildRequires:  pkgconfig(pangoft2)
BuildRequires:  pkgconfig(harfbuzz)
BuildRequires:  pkgconfig(wayland-egl)
BuildRequires:  stb_image_resize2-devel
BuildRequires:  glib2-devel
BuildRequires:  systemd-rpm-macros

Requires:       xdg-desktop-portal
Provides:       xdg-desktop-portal-umbriel = %{version}-%{release}
Conflicts:      xdg-desktop-portal-umbriel
Conflicts:      xdg-desktop-portal-umbriel-nightly

%description
An unofficial Git snapshot of Umbriel's XDG Desktop Portal backend,
including its screen and window sharing picker. Provides
ScreenCast, Screenshot, InputCapture, and GlobalShortcuts portals.

%prep
%autosetup -n xdg-desktop-portal-umbriel-%{upstream_version}

%build
%meson --buildtype=release -Dtests=false -Dpicker=true
%meson_build

%install
%meson_install

%post
%systemd_user_post xdg-desktop-portal-umbriel.service

%preun
%systemd_user_preun xdg-desktop-portal-umbriel.service

%files
%license LICENSE
%doc README.md
%{_libexecdir}/xdg-desktop-portal-umbriel
%{_libexecdir}/umbriel-share-picker
%{_bindir}/umbriel-global-shortcuts-editor
%{_datadir}/xdg-desktop-portal/portals/umbriel.portal
%{_datadir}/xdg-desktop-portal/umbriel-portals.conf
%{_datadir}/xdg-desktop-portal-umbriel/assets/
%{_datadir}/dbus-1/services/org.freedesktop.impl.portal.desktop.umbriel.service
%{_userunitdir}/xdg-desktop-portal-umbriel.service
