# Icinga2 USB-Ampel

Shows the worst confirmed [Icinga2](https://icinga.com/) state on a Cleware USB traffic light connected to a Raspberry Pi.

> **Status:** not yet run on real hardware as a whole. The tests use a fake Icinga2 and fake system commands. See [Open points](#open-points).

This is an independent project. It is not affiliated with or endorsed by Icinga or Cleware; their names belong to their owners.

## Signals

| Light | Meaning |
| --- | --- |
| Red | A service is CRITICAL or a host is DOWN, not acknowledged and not in downtime |
| Red and yellow | Such a problem is acknowledged or in an active downtime, and there is no new one |
| Yellow | A service is WARNING or UNKNOWN, or a host or service has not been checked yet |
| Green | Icinga2 reports none of the above |
| Off | The state is unknown |

The most severe state wins. Only confirmed (hard) states count. While a DOWN host is acknowledged or in downtime, its services count the same way.

The light goes off:

- until the first data has arrived and the clock is synchronised
- after 120 seconds without a successful update
- when Icinga2 has run no checks for 10 minutes
- when Icinga2 returns no hosts and no services
- when the service stops, crashes or hangs, or the Pi shuts down

## Requirements

- Raspberry Pi with Raspbian / Raspberry Pi OS and systemd
- Python 3 (standard library only)
- `clewarecontrol` and a Cleware USB traffic light
- Icinga2 with the REST API enabled, and an API user with `objects/query/Host` and `objects/query/Service`

## Installation

A Debian package is described under [Debian package](#debian-package). For a manual installation, follow the [user guide](USER-GUIDE-icinga2-usb-ampel.md). It covers the API user, the service user, the device rule, the certificate, the configuration and the systemd service.

## Configuration

Copy [`config.ini`](config.ini) to `/etc/icinga-ampel/config.ini`, owned by `root`, group `icinga-ampel`, mode `0640`. It holds the API password, so never commit your real copy.

| Setting | Meaning |
| --- | --- |
| `[icinga] url` | API address, `https` only. The name must match the certificate |
| `[icinga] user`, `password` | Read-only API user |
| `[icinga] ca_file` | CA certificate of your Icinga2 installation |
| `[light] command` | Path or name of `clewarecontrol` |
| `[service] poll_interval` | 1 to 15 seconds |

## Usage

```sh
sudo systemctl enable --now icinga-ampel      # start now and at boot
sudo journalctl -u icinga-ampel -n 50         # why is it this colour?

sudo systemctl stop icinga-ampel              # required before the lamp test
sudo -u icinga-ampel python3 /opt/icinga-ampel/ampel.py --test
sudo systemctl start icinga-ampel
```

## Debian package

The [GitHub workflow](.github/workflows/debian-obs.yml) builds and checks the package, then uploads the source package to `home:udoseidel/icinga2usbampel` on the openSUSE Build Service, which builds it for the Debian and Raspbian repositories of that project. The package has no compiled code, so one `_all.deb` serves every architecture. Only pushes to `main` and manual runs on `main` upload. It needs the repository secret `OBS_API_TOKEN` with the content of an `oscrc` file.

The version is the one in `debian/changelog` with the workflow run number appended.

After installing `icinga-ampel_*_all.deb` with `sudo apt install ./icinga-ampel_*_all.deb`:

1. `clewarecontrol` is only a recommended dependency, so check that it is installed: `clewarecontrol -l`.
2. Edit `/etc/icinga-ampel/config.ini` and copy the CA certificate to `/etc/icinga-ampel/ca.crt`, owned by `root`, group `icinga-ampel`, mode `0640`.
3. Run `sudo systemctl enable --now icinga-ampel`.

The package creates the service user and installs the device rule and the systemd unit. The program is in `/usr/share/icinga-ampel/`, not `/opt/icinga-ampel/`, so the lamp test is `sudo -u icinga-ampel python3 /usr/share/icinga-ampel/ampel.py --test`.

`sudo apt remove icinga-ampel` uninstalls the program; `apt purge` also deletes `config.ini`.

If you installed manually before, first remove `/etc/systemd/system/icinga-ampel.service` and `/etc/udev/rules.d/60-icinga-ampel.rules`, which would override the packaged files.

## Development

```sh
python3 -m unittest discover -s tests -t .
```

No light, Icinga2 or systemd is needed. The end-to-end tests use `openssl` and are skipped without it.

| Path | Content |
| --- | --- |
| `ampel.py` | Entry point: service, `--test`, `--off` |
| `icinga_ampel/rules.py` | Colour rules |
| `icinga_ampel/icinga.py` | REST API access |
| `icinga_ampel/light.py` | Light control through `clewarecontrol` |
| `icinga_ampel/service.py` | Polling loop, stale data, logging, watchdog |
| `icinga-ampel.service` | systemd unit |
| `icinga-ampel.udev` | udev rule giving the service user access to the light |
| `tests/` | Unit and end-to-end tests |

## Documentation

- [Product requirements](PRD-icinga2-usb-ampel.md)
- [Design note](DESIGN-icinga2-usb-ampel.md)
- [User guide](USER-GUIDE-icinga2-usb-ampel.md) (draft)
- Legend card to put next to the light: [PDF](LEGEND-CARD-icinga2-usb-ampel.pdf), [HTML](LEGEND-CARD-icinga2-usb-ampel.html)

## Open points

These assumptions still need to be checked on real systems:

- Switch numbers 0, 1 and 2 are the red, yellow and green lamps
- `clewarecontrol` reports failures through its exit code
- `last_hard_state` holds the last confirmed state while a state is soft
- A never-checked object has no check result
- `last_check` also reflects passive check results

The Debian package has not been installed on a Raspberry Pi yet. The [user guide](USER-GUIDE-icinga2-usb-ampel.md) still describes the manual installation.

## Limitations

- If the Raspberry Pi freezes, the light may keep its last colour.
- If an agent stops reporting or a check is disabled, an old OK can remain and the light can stay green.
- The light does not show which host or service has the problem; the log does.
- There are no notifications of any kind.

## License

Copyright (C) 2026 Udo Seidel

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but **without any warranty**; without even the implied warranty of merchantability or fitness for a particular purpose. See the [LICENSE](LICENSE) file for details.
