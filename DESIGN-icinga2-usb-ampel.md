# Design note: Icinga2 USB-Ampel

The program is written in Python, drives the light through clewarecontrol and is supervised by systemd. The requirements are in [the PRD](PRD-icinga2-usb-ampel.md).

## Decisions

| Topic | Decision | Reason |
| --- | --- | --- |
| Language | Python | The maintainer is comfortable with it, and speed is not a concern |
| Light control | Call clewarecontrol, kept in a separate part of the program | Already tested on the Raspberry Pi; it can be replaced without touching the colour rules |
| Service manager | systemd runs and restarts the program | Already part of Raspberry Pi OS |
| Packaging | A Debian and a Fedora package, both named `icinga-ampel` and independent of the architecture, built on the openSUSE Build Service from GitHub workflows | Meets the single-file requirement; `apt` or `dnf` installs, upgrades and removes it |

## Handling F10

1. When the service ends for any reason, systemd runs a separate step that turns all lamps off.
2. systemd then restarts the service.
3. The light stays off until the service has fresh data.

A hung program is caught by the systemd watchdog. The service reports regularly that it is working; if the reports stop, systemd ends it and the steps above follow.

A frozen Raspberry Pi is not covered. This is an accepted risk in the PRD.

## Detecting stopped checks (F11)

On each poll, the program takes the newest `last_check` across all hosts and services. If it is more than 10 minutes old, the light goes off.

This needs only the API permissions `objects/query/Host` and `objects/query/Service`. It is based on the Icinga2 documentation ([object types](https://icinga.com/docs/icinga-2/latest/doc/09-object-types/), [API](https://icinga.com/docs/icinga-2/latest/doc/12-icinga2-api/)) and is not yet tested. The pages read do not say whether passive results update `last_check`.

## Reading states (F3, F4)

On each poll, the program reads all hosts and all services, and requests each service's host data along with it.

| Question | How the program answers it |
| --- | --- |
| Is the state confirmed? | `state_type` 1 is hard: use `state`. `state_type` 0 is soft: use `last_hard_state` |
| Is it acknowledged? | `acknowledgement` is not 0 |
| Is it in an active downtime? | `downtime_depth` is above 0 |
| Does a DOWN host cover its services? | The program applies the PRD rule itself, using the host data returned with each service |

The attributes come from the Icinga2 documentation ([object types](https://icinga.com/docs/icinga-2/latest/doc/09-object-types/), [joins](https://icinga.com/docs/icinga-2/latest/doc/12-icinga2-api/)) and are not yet tested. The pages read do not say how a never-checked object appears, or what `last_hard_state` holds while a state is soft. Both must be checked on a test system.

## Logging (F13)

The program writes to the system journal whenever the colour or the set of problems behind it changes. Each entry names the colour and all hosts and services behind it, or says why the light went off. Errors are logged too.

## Polling and switching off

A poll starts every 15 seconds, or at the configured shorter interval, measured from start to start. If polls fail, the program keeps the last signal for up to 120 seconds after the last successful update, then turns the light off (F11). An answer with no hosts or services turns it off at once.

## User, settings and password

The service runs as its own system user, `icinga-ampel`, with no login, password or `sudo` rights. The device rule, [`icinga-ampel.udev`](icinga-ampel.udev), gives this user's group access to Cleware devices (USB vendor `0d50`), both as USB and as hidraw devices, because clewarecontrol uses one or the other depending on how it was built. The service, the "all off" step and the test mode all run as this user.

Settings and the password are kept in `/etc/icinga-ampel/config.ini`. The file belongs to `root`, the service's group can read it and nobody else can (mode `0640`). Changes take effect after a restart.

| Setting | Example or default |
| --- | --- |
| Icinga2 address and port | `icinga.example.internal`, 5665 |
| API user and password | A read-only account used only by the light |
| CA certificate file | Used to verify the TLS certificate |
| Polling interval | 15 seconds, which is also the maximum |

The 120-second and 10-minute limits from F11 are fixed, not settings. The password is stored unencrypted, so `root` or anyone with the SD card can read it.

## Robustness rules

- systemd never gives up restarting the service, and pauses 10 seconds between attempts (F6).
- The watchdog report comes from the same loop that reads Icinga2 and sets the light, so a hung loop is noticed. The watchdog allows 60 seconds between reports.
- Every call to Icinga2 and clewarecontrol has a time limit of 5 seconds, including the "all off" step.
- The program turns all lamps off as soon as it starts, in case an old colour is still lit.
- The light stays off until the Raspberry Pi reports that its clock is synchronised.
- The program resends the whole signal on every poll. This corrects a failed command for one lamp and covers replugging (F14).
- The service is stopped before the test mode (F8) runs, and started again afterwards.
- The clocks of the Raspberry Pi and the Icinga2 server are kept synchronised, because F11 compares their times.

## Packaging, install and uninstall

The PRD requires that only a single file needs to be copied to the Raspberry Pi. That file is the package: Debian for Raspberry Pi OS and Debian, RPM for Fedora. It can also be installed from the download repository. The steps are in the [user guide](USER-GUIDE-icinga2-usb-ampel.md).

| Topic | Behaviour |
| --- | --- |
| Program | Installed in `/usr/share/icinga-ampel/`; a manual installation uses `/opt/icinga-ampel/` |
| Service user and device rule | Set up by the package |
| Configuration | The template is installed as `/etc/icinga-ampel/config.ini`; a configuration you have changed is not overwritten |
| Service | Not enabled or started on install, because the configuration still holds placeholders; restarted on upgrade if running |
| Uninstall | `apt remove` or `dnf remove` stops the service and removes the program. `apt purge` also deletes `config.ini`; `dnf` keeps a changed one as `config.ini.rpmsave` |

The configuration and the CA certificate are still set up by hand. `clewarecontrol` is only a recommended dependency.

## To verify in milestone 1

- [x] Passed: a normal user can control the light without sudo
- [ ] All lamps go off when the service is stopped
- [ ] All lamps go off when the service is killed
- [ ] All lamps go off when the service is suspended, so that it hangs
- [ ] All lamps go off when the Raspberry Pi shuts down
- [ ] The correct signal returns after the light is replugged (F14)
- [ ] The light goes off 10 minutes after active checks are stopped on a test system (F11)
- [ ] Each row of the PRD colour table gives the right signal, including the DOWN host rules
- [ ] A never-checked object shows yellow, and a soft state does not change the light
- [ ] The correct signal returns after a reboot (F6)
- [ ] The service keeps restarting after repeated crashes
- [ ] The light stays off while the clock is not synchronised

## Installation checklist

On the Icinga2 server:

- [ ] The API is enabled and reachable from the Raspberry Pi
- [ ] A read-only API user can query all hosts and services
- [ ] The CA certificate is copied to the Raspberry Pi

On the Raspberry Pi:

- [ ] Raspbian is up to date and the clock is synchronised
- [ ] Python 3 and any libraries the program needs are installed
- [ ] clewarecontrol is installed and finds the light
- [ ] The `icinga-ampel` user exists
- [ ] The device rule lets that user control the light without `sudo`
- [ ] The program is installed, and the service user cannot change it
- [ ] The configuration file is in place with mode `0640`
- [ ] The systemd service starts at boot, with unlimited restarts, the watchdog and the "all off" step

Before handover:

- [ ] The test mode lights every signal
- [ ] The milestone 1 checks pass
- [ ] The legend card is next to the light (F12)
