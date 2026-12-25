Name:          dns-manager
Version:       5.0
Release:       alt2
License:       %gpl3only
Group:         System/Configuration/Other
Source:        %name-v%version.tgz
BuildArch:     noarch

Summary:       Graphical DNS management utility for Samba AD
Url:           https://github.com/x09/dns-manager

BuildRequires: 	rpm-build-licenses
BuildRequires: 	rpm-build-python3
BuildRequires:  gettext-tools

%add_python3_compile_include %_datadir/%name

Requires: 	python3-modules-tkinter
Requires:	python3-module-samba
Requires:	dns-manager-common = %version-%release
Requires: 	python3

%description
A graphical DNS management utility for GNU/Linux, similar to Microsoft DNS Manager,
connecting to the Samba DC's built-in DNS server via MS-DNSP (DCERPC) protocol.

%description -l ru_RU.UTF-8
Графическая утилита для GNU/Linux — аналог Microsoft DNS Manager.
Подключается к DNS-серверу, встроенному в контроллер домена Samba DC,
по протоколу MS-DNSP (DCERPC).

# ---------------------------------------------------------------
%package 	common
Summary: 	Files used by dns-manager
Group: 		System/Configuration/Other
Requires:	python3-module-samba
Requires: 	python3
BuildArch: 	noarch

%description common
Common files by dns-manager

# ---------------------------------------------------------------
%package 	tui
Summary: 	DNS management tui-utility for Samba AD
Group: 		System/Configuration/Other
Requires: 	dns-manager-common = %version-%release
Requires:	python3-module-samba
Requires: 	python3-module-urwid
Requires: 	python3
BuildArch: 	noarch

%description tui
A text user interface DNS management utility for GNU/Linux, similar to Microsoft DNS Manager,
connecting to the Samba DC's built-in DNS server via MS-DNSP (DCERPC) protocol.

%description -l ru_RU.UTF-8 tui
Консольная утилита для GNU/Linux — аналог Microsoft DNS Manager.
Подключается к DNS-серверу, встроенному в контроллер домена Samba DC,
по протоколу MS-DNSP (DCERPC).

%prep
%setup -n %name-v%version

%build
for language in ru en; do
    msgfmt --check -o dnsmgr/locale/$language/LC_MESSAGES/dnsmgr.mo \
        dnsmgr/locale/$language/LC_MESSAGES/dnsmgr.po
done

%install
for language in ru en; do
	mkdir -p %buildroot/%_datadir/locale/$language/LC_MESSAGES/
	install -m644 dnsmgr/locale/$language/LC_MESSAGES/dnsmgr.mo %buildroot/%_datadir/locale/$language/LC_MESSAGES/
done

mkdir -p %buildroot/%_datadir/%name/dnsmgr/tui
install -m644 dnsmgr/*.py %buildroot/%_datadir/%name/dnsmgr/
install -m644 dnsmgr/tui/*.py %buildroot/%_datadir/%name/dnsmgr/tui/

mkdir -p  %buildroot/%_desktopdir
cp %name.desktop %buildroot/%_desktopdir/%name.desktop

mkdir -p  %buildroot/%_iconsdir
for s in 32x32 64x64 128x128 256x256; do
    mkdir -p %buildroot/%_iconsdir/hicolor/$s/apps/
    cp icons/$s/%name.png %buildroot/%_iconsdir/hicolor/$s/apps/%name.png
done

mkdir -p %buildroot/%_bindir/
cp %name.py %buildroot/%_bindir/dns-manager
cp %name-tui.py %buildroot/%_bindir/dns-manager-tui
chmod 755 %buildroot/%_bindir/dns-manager
chmod 755 %buildroot/%_bindir/dns-manager-tui

%files
%_bindir/dns-manager
%_iconsdir/hicolor/*/apps/%name.png
%_desktopdir/%name.desktop
%_datadir/%name/dnsmgr/dialogs.py
%_datadir/%name/dnsmgr/mainwindow.py
%_datadir/%name/dnsmgr/icons.py
%_datadir/%name/dnsmgr/__pycache__/dialogs.*.pyc
%_datadir/%name/dnsmgr/__pycache__/mainwindow.*.pyc
%_datadir/%name/dnsmgr/__pycache__/icons.*.pyc

%files common
%doc README.md LICENSE
%dir %_datadir/%name
%dir %_datadir/%name/dnsmgr
%dir %_datadir/%name/dnsmgr/__pycache__
%_datadir/%name/dnsmgr/*.py
%_datadir/%name/dnsmgr/__pycache__/*.pyc
%exclude %_datadir/%name/dnsmgr/dialogs.py
%exclude %_datadir/%name/dnsmgr/mainwindow.py
%exclude %_datadir/%name/dnsmgr/icons.py
%exclude %_datadir/%name/dnsmgr/__pycache__/dialogs.*.pyc
%exclude %_datadir/%name/dnsmgr/__pycache__/mainwindow.*.pyc
%exclude %_datadir/%name/dnsmgr/__pycache__/icons.*.pyc
%_datadir/locale/ru/LC_MESSAGES/dnsmgr.mo
%_datadir/locale/en/LC_MESSAGES/dnsmgr.mo

%files tui
%_bindir/dns-manager-tui
%_datadir/%name/dnsmgr/tui

%changelog
* Fri Dec 25 2026 Anton Shevtsov <shevtsov.anton@gmail.com> 5.0-alt2
- Fix GUI/TUI record context, TXT editing, dialogs and zone export
- Handle Kerberos ticket detection timeout
- Correct translation installation and separate GUI/TUI dependencies

* Thu Dec 24 2026 Evgenii Sozonov <arzdez@altlinux.org> 5.0-alt1
- New version

* Tue Jul 28 2026 Anton Shevtsov <shevtsov.anton@gmail.com> 4.0-alt1
- Added TUI (Text User Interface) version
- Split the project into three separate RPM packages

* Thu Jul 23 2026 Anton Shevtsov <shevtsov.anton@gmail.com> 3.5-alt1
- Implemented export to CSV format
- Updated and redesigned the About window

* Thu Jul 23 2026 Anton Shevtsov <shevtsov.anton@gmail.com> 3.5-alt1
- Batch DNS record deletion with filtering

* Thu Jul 23 2026 Anton Shevtsov <shevtsov.anton@gmail.com> 3.4-alt1
- Add multilingual interface

* Mon Jul 20 2026 Anton Shevtsov <shevtsov.anton@gmail.com> 3.3-alt1
- Kerberos fixes

* Mon Jul 20 2026 Anton Shevtsov <shevtsov.anton@gmail.com> 3.2-alt1
- New version

* Wed Jul 15 2026 Anton Shevtsov <shevtsov.anton@gmail.com> 3.1-alt1
- New version
