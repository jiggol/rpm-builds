# Based on Terra Luciole packaging by Cypress Reed and upstream PACKAGING.md.
%global appid dev.noctalia.luciole
%{!?upstream_version:%global upstream_version 1.2.0}
%{!?upstream_revision:%global upstream_revision unknown}

%{!?snapshot:%global snapshot git0.unknown}
Name:       luciole-git
Version:    %{upstream_version}^%{snapshot}
# New upstream versions start at packaging revision 1.
%global packaging_revision 1
%if "%{upstream_version}" == "1.2.0"
%global packaging_revision 2
%endif
Release:    %{packaging_revision}%{?dist}
Summary:    A native file manager with list, grid, and Miller column support for Wayland

License:    MIT
URL:        https://github.com/noctalia-dev/luciole
Source0:    luciole-%{upstream_version}.tar.gz
Source1:    %{appid}.metainfo.xml

BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib
BuildRequires:  meson >= 1.1
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-protocols) >= 1.49
BuildRequires:  pkgconfig(wayland-scanner)
BuildRequires:  pkgconfig(wayland-egl)
BuildRequires:  pkgconfig(wayland-cursor)
BuildRequires:  pkgconfig(egl)
BuildRequires:  pkgconfig(glesv2)
BuildRequires:  pkgconfig(gio-2.0) >= 2.76
BuildRequires:  pkgconfig(gio-unix-2.0) >= 2.76
BuildRequires:  pkgconfig(libxml-2.0) >= 2.9
BuildRequires:  pkgconfig(cairo-ft)
BuildRequires:  pkgconfig(pangocairo)
BuildRequires:  pkgconfig(pangoft2)
BuildRequires:  pkgconfig(glib-2.0)
BuildRequires:  pkgconfig(freetype2)
BuildRequires:  pkgconfig(fontconfig)
BuildRequires:  pkgconfig(cairo)
BuildRequires:  pkgconfig(pango) >= 1.50
BuildRequires:  pkgconfig(harfbuzz)
BuildRequires:  pkgconfig(xkbcommon)
BuildRequires:  pkgconfig(gdk-pixbuf-2.0) >= 2.42
BuildRequires:  pkgconfig(librsvg-2.0)
BuildRequires:  pkgconfig(libpng)
BuildRequires:  pkgconfig(libarchive)
BuildRequires:  pkgconfig(liblzma)
BuildRequires:  pkgconfig(libacl)
BuildRequires:  pkgconfig(tomlplusplus) >= 3.4
BuildRequires:  pkgconfig(nlohmann_json)
BuildRequires:  pkgconfig(libcurl) >= 7.85
BuildRequires:  stb_image_resize2-devel

Requires:       gvfs
Recommends:     udisks2
Requires:       shared-mime-info
Requires:       gsettings-desktop-schemas
Requires:       dconf

Recommends:     adwaita-icon-theme
Recommends:     hicolor-icon-theme
Recommends:     glycin-loaders
Recommends:     glib-networking
Recommends:     (ffmpeg-free or ffmpeg)
Recommends:     ffmpegthumbnailer
Recommends:     poppler-utils
Recommends:     7zip
Recommends:     gvfs-smb
Recommends:     dejavu-sans-fonts
Recommends:     bat
Recommends:     bubblewrap
Recommends:     xdg-terminal-exec
Recommends:     xdg-desktop-portal
Recommends:     gvfs-mtp
Recommends:     gvfs-afc

Conflicts:      luciole-nightly
Provides:       luciole = %{version}-%{release}
Conflicts:      luciole

%description
Luciole is a native Wayland file manager with list,
grid and optional Miller column views, tabs, split view and a side preview.

%prep
%autosetup -n luciole-%{upstream_version}

%build
%meson --buildtype=release -Dtests=disabled -Dnative_optimizations=false -Dbuild_revision=%{upstream_revision}
%meson_build

%install
%meson_install
install -D -m0644 %{SOURCE1} %{buildroot}%{_metainfodir}/%{appid}.metainfo.xml
rm %{buildroot}%{_defaultlicensedir}/luciole/LICENSE

%check
%{buildroot}%{_bindir}/luciole --version
desktop-file-validate %{buildroot}%{_datadir}/applications/%{appid}*.desktop
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/%{appid}.metainfo.xml

%files
%license LICENSE
%doc README.md CONTRIBUTING.md PACKAGING.md docs/
%license %{_datadir}/luciole/assets/fonts/tabler-icons-license.txt
%{_bindir}/luciole
%dir %{_datadir}/luciole
%dir %{_datadir}/luciole/assets
%dir %{_datadir}/luciole/assets/fonts
%{_datadir}/luciole/assets/fonts/noctalia-tabler.ttf
%{_datadir}/luciole/assets/fonts/tabler.json
%{_datadir}/luciole/assets/translations/
%{_datadir}/dbus-1/services/%{appid}.FileManager1.service
%{_datadir}/dbus-1/services/org.freedesktop.impl.portal.desktop.luciole.service
%{_datadir}/xdg-desktop-portal/portals/luciole.portal
%{_datadir}/applications/%{appid}.desktop
%{_datadir}/applications/%{appid}-chooser.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{appid}.svg
%{_metainfodir}/%{appid}.metainfo.xml
%{_datadir}/bash-completion/completions/luciole
%{_datadir}/zsh/site-functions/_luciole
%{_datadir}/fish/vendor_completions.d/luciole.fish
