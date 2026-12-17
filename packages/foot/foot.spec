# Based on Fedora's foot 1.28.0-2 SPEC (Aleksei Bavshin, Jakub Jelen).
# Local changes: SCM pilot with signed upstream release and independent stable/git tracks.
%global foot_terminfo foot-extra
%global default_terminfo foot
%global fcft_minver 3.3.1
%{!?upstream_version:%global upstream_version 1.28.0}

Name:           foot
Version:        %{upstream_version}
# New upstream versions start at packaging revision 1.
%global packaging_revision 1
%if "%{upstream_version}" == "1.28.0"
%global packaging_revision 102
%endif
Release:        %{packaging_revision}%{?dist}
Summary:        Fast, lightweight and minimalistic Wayland terminal emulator

License:        MIT AND CC-BY-SA-4.0
URL:            https://codeberg.org/dnkl/foot
Source0:        %{url}/releases/download/%{version}/foot-%{version}.tar.gz
Source1:        %{url}/releases/download/%{version}/foot-%{version}.tar.gz.sig
Source2:        gpgkey-5BBD4992C116573F.asc
Source3:        org.codeberg.dnkl.foot.metainfo.xml

BuildRequires:  gcc
BuildRequires:  openpgpverify
BuildRequires:  libappstream-glib
BuildRequires:  meson >= 0.59.0
BuildRequires:  desktop-file-utils
BuildRequires:  python3
BuildRequires:  systemd-rpm-macros
BuildRequires:  libutempter
BuildRequires:  pkgconfig(fcft) >= %{fcft_minver}
BuildRequires:  pkgconfig(fontconfig)
BuildRequires:  pkgconfig(libutf8proc)
BuildRequires:  pkgconfig(pixman-1)
BuildRequires:  pkgconfig(scdoc)
BuildRequires:  pkgconfig(systemd)
BuildRequires:  pkgconfig(tllist) >= 1.1.0
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-cursor)
BuildRequires:  pkgconfig(wayland-protocols) >= 1.41
BuildRequires:  pkgconfig(wayland-scanner)
BuildRequires:  pkgconfig(xkbcommon)
BuildRequires:  tllist-static

Requires:       fcft%{?_isa} >= %{fcft_minver}
Recommends:     ncurses-base
Requires:       (ncurses-base >= 6.4-5.20230520 if ncurses-base)
Requires:       (%{name}-terminfo = %{version}-%{release} if %{name}-terminfo)
Recommends:     /usr/bin/notify-send
Recommends:     /usr/bin/xdg-open
Requires:       hicolor-icon-theme
Conflicts:      foot-git

%description
Fast, lightweight and minimalistic Wayland terminal emulator.

%package        terminfo
Summary:        Terminfo files for the foot terminal
BuildRequires:  /usr/bin/tic
Requires:       ncurses-base
Conflicts:      foot-git-terminfo

%description    terminfo
%{summary}.

%prep
%{openpgpverify} --keyring='%{SOURCE2}' --signature='%{SOURCE1}' --data='%{SOURCE0}'
%autosetup -n foot-%{version} -p1

%build
%meson \
    -Dterminfo-base-name=%{foot_terminfo} \
    -Ddefault-terminfo=%{default_terminfo}
%meson_build

%install
%meson_install
install -D -pv -m0644 %{SOURCE3} %{buildroot}%{_metainfodir}/org.codeberg.dnkl.foot.metainfo.xml
# Will be installed to correct location with RPM macros.
rm %{buildroot}%{_docdir}/foot/LICENSE

%check
%meson_test
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/*.metainfo.xml
desktop-file-validate \
    %{buildroot}/%{_datadir}/applications/foot*.desktop

%post
%systemd_user_post foot-server.{service,socket}

%preun
%systemd_user_preun foot-server.{service,socket}

%files
%license LICENSE
%dir %{_sysconfdir}/xdg/foot
%config(noreplace) %{_sysconfdir}/xdg/foot/foot.ini
%{_bindir}/foot
%{_bindir}/footclient
%{_datadir}/foot/
%{_datadir}/applications/foot*.desktop
%{_datadir}/icons/hicolor/48x48/apps/foot.png
%{_datadir}/icons/hicolor/scalable/apps/foot.svg
%{_metainfodir}/org.codeberg.dnkl.foot.metainfo.xml
%{bash_completions_dir}/foot*
%{fish_completions_dir}/foot*
%{zsh_completions_dir}/_foot*
%dir %{_docdir}/foot
%doc %{_docdir}/foot/CHANGELOG.md
%doc %{_docdir}/foot/README.md
%{_mandir}/man1/foot.1*
%{_mandir}/man1/footclient.1*
%{_mandir}/man5/foot.ini.5*
%{_mandir}/man7/foot-ctlseqs.7*
%{_userunitdir}/foot-server.service
%{_userunitdir}/foot-server.socket

%files terminfo
%license LICENSE
%dir %{_datadir}/terminfo/f
%{_datadir}/terminfo/f/%{foot_terminfo}
%{_datadir}/terminfo/f/%{foot_terminfo}-direct
