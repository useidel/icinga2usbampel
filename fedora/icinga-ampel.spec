# The GitHub workflow replaces the version with the one from debian/changelog
# plus its run number.
Name:           icinga-ampel
Version:        0.1.0
Release:        1%{?dist}
Summary:        Show the worst Icinga2 state on a Cleware USB traffic light
License:        GPL-3.0-or-later
URL:            https://github.com/useidel/icinga2usbampel
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  systemd-rpm-macros
Requires:       python3
Requires:       systemd-udev
Recommends:     clewarecontrol
%{?systemd_requires}

%description
A service that reads host and service states from the Icinga2 REST API and
shows the worst confirmed one on a Cleware USB traffic light.

The light is switched with clewarecontrol.

%prep
%autosetup

%build
# The unit in the project folder is for a manual install in /opt.
sed 's|/opt/icinga-ampel/|%{_datadir}/%{name}/|g' icinga-ampel.service > fedora/icinga-ampel.service
echo 'u icinga-ampel - "Icinga2 USB-Ampel"' > fedora/icinga-ampel.sysusers

%install
install -d %{buildroot}%{_datadir}/%{name}/icinga_ampel
install -m 755 ampel.py %{buildroot}%{_datadir}/%{name}/
install -m 644 config.ini %{buildroot}%{_datadir}/%{name}/
install -m 644 icinga_ampel/*.py %{buildroot}%{_datadir}/%{name}/icinga_ampel/
install -D -m 644 fedora/icinga-ampel.service %{buildroot}%{_unitdir}/icinga-ampel.service
install -D -m 644 fedora/icinga-ampel.sysusers %{buildroot}%{_sysusersdir}/icinga-ampel.conf
install -D -m 644 icinga-ampel.udev %{buildroot}%{_udevrulesdir}/60-icinga-ampel.rules
# The configuration holds the API password: only the service may read it.
install -d -m 750 %{buildroot}%{_sysconfdir}/%{name}
install -m 640 config.ini %{buildroot}%{_sysconfdir}/%{name}/config.ini

# The tests run in the GitHub workflow. Their timing limits are not meant for
# slow or emulated build hosts.

%post
# Apply the device rule to a light that is already plugged in.
if [ -d /run/udev ]; then
    udevadm control --reload-rules || :
    udevadm trigger --action=add --subsystem-match=usb --subsystem-match=hidraw || :
fi
# The configuration still holds placeholders: the preset leaves it disabled.
%systemd_post icinga-ampel.service

%preun
# Stops the service on removal, so that the lamps are switched off.
%systemd_preun icinga-ampel.service

%postun
%systemd_postun_with_restart icinga-ampel.service

%files
%license LICENSE
%doc README.md USER-GUIDE-icinga2-usb-ampel.md
%doc LEGEND-CARD-icinga2-usb-ampel.html LEGEND-CARD-icinga2-usb-ampel.pdf
%{_datadir}/%{name}/
%{_unitdir}/icinga-ampel.service
%{_sysusersdir}/icinga-ampel.conf
%{_udevrulesdir}/60-icinga-ampel.rules
%dir %attr(0750,root,icinga-ampel) %{_sysconfdir}/%{name}
%config(noreplace) %attr(0640,root,icinga-ampel) %{_sysconfdir}/%{name}/config.ini

%changelog
* Wed Dec 23 2026 Udo Seidel <udoseidel@gmx.de> - 0.1.0-1
- First Fedora package.
