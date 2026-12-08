%{!?upstream_version:%global upstream_version 1.28.0}
%{!?snapshot:%global snapshot git0.unknown}
Name:           foot-git
Version:        %{upstream_version}
Release:        0.%{snapshot}.1%{?dist}
Summary:        Fast, lightweight Wayland terminal emulator
License:        MIT AND CC-BY-SA-4.0
URL:            https://codeberg.org/dnkl/foot
Source0:        foot-%{version}.tar.gz

BuildRequires:  gcc
BuildRequires:  meson
BuildRequires:  ninja-build
BuildRequires:  pkgconfig
BuildRequires:  pkgconfig(fcft)
BuildRequires:  pkgconfig(tllist)
BuildRequires:  pkgconfig(fontconfig)
BuildRequires:  pkgconfig(freetype2)
BuildRequires:  pkgconfig(pixman-1)
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-cursor)
BuildRequires:  pkgconfig(wayland-scanner)
BuildRequires:  pkgconfig(wayland-protocols)
BuildRequires:  pkgconfig(xkbcommon)
BuildRequires:  pkgconfig(libutf8proc)
BuildRequires:  ncurses-devel
BuildRequires:  /usr/bin/tic
BuildRequires:  scdoc
BuildRequires:  systemd-devel
BuildRequires:  systemd-rpm-macros
BuildRequires:  pkgconfig(systemd)
BuildRequires:  bash-completion
BuildRequires:  libutempter-devel
BuildRequires:  python3
Requires:       %{name}-terminfo = %{version}-%{release}
Requires:       hicolor-icon-theme
Recommends:     libnotify
Recommends:     xdg-utils
Provides:       foot = %{version}-%{release}
Conflicts:      foot

%description
Unofficial Fedora Git snapshot of the fast, lightweight Wayland terminal emulator.

%package terminfo
Summary:        Terminfo for %{name}
BuildArch:      noarch
Provides:       foot-terminfo = %{version}-%{release}
Conflicts:      foot-terminfo

%description terminfo
Terminal capability definitions for foot and foot-direct.

%prep
%autosetup -n foot-%{version}

%build
%meson --wrap-mode=nodownload -Dtests=false -Ddocs=enabled -Dgrapheme-clustering=enabled -Dsystemd-units-dir=%{_userunitdir}
%meson_build

%install
%meson_install
# Keep the upstream terminfo files in a separate package, regardless of tic's
# character or hexadecimal directory naming convention.
find %{buildroot}%{_datadir}/terminfo -type f -o -type l | sed 's|^%{buildroot}||' > terminfo.files
test -s terminfo.files
# Enumerate the actual upstream-installed files rather than claiming shared
# parent directories such as /usr/share/applications or /usr/bin.
find %{buildroot} \( -type f -o -type l \) ! -path '%{buildroot}%{_datadir}/terminfo/*' | sort | while IFS= read -r f; do
    path="${f#%{buildroot}}"
    case "$path" in
        %{_sysconfdir}/xdg/foot/*) echo "%%config(noreplace) $path" ;;
        %{_mandir}/*) echo "$path*" ;;
        *) echo "$path" ;;
    esac
done > foot.files
test -s foot.files

%files -f foot.files
%dir %{_sysconfdir}/xdg/foot
%dir %{_datadir}/foot
%license LICENSE

%files terminfo -f terminfo.files
