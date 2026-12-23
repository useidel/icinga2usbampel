# User guide: Icinga2 USB-Ampel

**Draft.** These steps have not been run as a whole.

## Installation

There are three ways to install on the Raspberry Pi: the [Debian package](#install-the-debian-package) (Raspberry Pi OS and Debian), the [Fedora package](#install-the-fedora-package) or a [manual installation](#manual-installation). Use one of them. All need the API user on the Icinga2 server first.

### On the Icinga2 server

1. If the API is not enabled yet, enable it and restart Icinga2. In a setup with satellites or agents it is normally enabled already, so skip this step.

   ```
   sudo icinga2 api setup
   sudo systemctl restart icinga2
   ```

2. Create a read-only API user, for example in `/etc/icinga2/conf.d/api-users.conf`. Use your own password. If your setup does not load `conf.d`, put it where your other configuration lives.

   ```
   object ApiUser "icinga-ampel" {
     password = "<password>"
     permissions = [ "objects/query/Host", "objects/query/Service" ]
   }
   ```

3. Check the configuration and restart.

   ```
   sudo icinga2 daemon -C
   sudo systemctl restart icinga2
   ```

4. Copy the CA certificate, usually `/var/lib/icinga2/certs/ca.crt`, to the Raspberry Pi. Do not copy any `.key` file.

### Install the Debian package

The package is built on the openSUSE Build Service for Raspberry Pi OS and Debian 12 and 13. It creates the `icinga-ampel` service user and installs the program, the device rule and the systemd service.

If you installed manually before, first remove `/etc/systemd/system/icinga-ampel.service` and `/etc/udev/rules.d/60-icinga-ampel.rules`, which would override the packaged files.

1. Check that the clock is synchronised. The output should show `System clock synchronized: yes`.

   ```
   timedatectl
   ```

2. Add the package repository. The commands pick the one that matches your system: `Raspbian` for 32-bit Raspberry Pi OS, `Debian` otherwise.

   ```
   . /etc/os-release
   case $ID in raspbian) dist=Raspbian ;; *) dist=Debian ;; esac
   repo=https://download.opensuse.org/repositories/home:/udoseidel/${dist}_$VERSION_ID
   sudo install -d -m 755 /etc/apt/keyrings
   curl -fsSL $repo/Release.key | sudo tee /etc/apt/keyrings/icinga-ampel.asc >/dev/null
   echo "deb [signed-by=/etc/apt/keyrings/icinga-ampel.asc] $repo/ /" | sudo tee /etc/apt/sources.list.d/icinga-ampel.list
   ```

3. Install the package.

   ```
   sudo apt update
   sudo apt install icinga-ampel
   ```

4. Plug in the light and check that it is found, then that the service user can control it. The last two commands switch the red lamp on and off again. `clewarecontrol` is only a recommended dependency of the package, so it may not have been installed with it.

   ```
   sudo clewarecontrol -l
   sudo -u icinga-ampel clewarecontrol -as 0 1
   sudo -u icinga-ampel clewarecontrol -as 0 0
   ```

5. Continue with [Configuration](#configuration). The service is neither started nor enabled until you do that there.

Later versions arrive with `sudo apt update && sudo apt upgrade`. Your configuration is kept, and a running service is restarted.

### Install the Fedora package

The package is built on the openSUSE Build Service for Fedora 44, 45 and Rawhide. It creates the `icinga-ampel` service user and installs the program, the device rule and the systemd service. It has not been tried on a running Fedora system.

If you installed manually before, first remove `/etc/systemd/system/icinga-ampel.service` and `/etc/udev/rules.d/60-icinga-ampel.rules`, which would override the packaged files.

1. Check that the clock is synchronised. The output should show `System clock synchronized: yes`.

   ```
   timedatectl
   ```

2. Add the package repository.

   ```
   . /etc/os-release
   sudo curl -fsSL -o /etc/yum.repos.d/icinga-ampel.repo https://download.opensuse.org/repositories/home:/udoseidel/Fedora_$VERSION_ID/home:udoseidel.repo
   ```

   On Rawhide, replace `Fedora_$VERSION_ID` with `Fedora_Rawhide`.

3. Install the package and `clewarecontrol`. `dnf` asks you to accept the signing key of the repository.

   ```
   sudo dnf install icinga-ampel clewarecontrol
   ```

4. Plug in the light and check that it is found, then that the service user can control it. The last two commands switch the red lamp on and off again.

   ```
   sudo clewarecontrol -l
   sudo -u icinga-ampel clewarecontrol -as 0 1
   sudo -u icinga-ampel clewarecontrol -as 0 0
   ```

5. Continue with [Configuration](#configuration). The service is neither started nor enabled until you do that there.

Later versions arrive with `sudo dnf upgrade`. Your configuration is kept, and a running service is restarted.

### Manual installation

1. Install the packages.

   ```
   sudo apt update
   sudo apt install python3 clewarecontrol
   ```

2. Check that the clock is synchronised. The output should show `System clock synchronized: yes`.

   ```
   timedatectl
   ```

3. Plug in the light and check that it is found.

   ```
   sudo clewarecontrol -l
   ```

4. Create the service user.

   ```
   sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin icinga-ampel
   ```

5. Copy the project folder to the Pi. In that folder, install the device rule [`icinga-ampel.udev`](icinga-ampel.udev), which lets the `icinga-ampel` group control Cleware devices. The installed file name must end in `.rules`.

   ```
   sudo install -m 644 icinga-ampel.udev /etc/udev/rules.d/60-icinga-ampel.rules
   sudo udevadm control --reload-rules
   ```

   Then unplug the light and plug it in again, so that the rule is applied.

6. Check that the service user can control the light. These commands switch the red lamp on and off again.

   ```
   sudo -u icinga-ampel clewarecontrol -as 0 1
   sudo -u icinga-ampel clewarecontrol -as 0 0
   ```

7. In the project folder, install the program and the systemd unit. The service is started at the end of Configuration.

   ```
   sudo install -d -m 755 /opt/icinga-ampel/icinga_ampel
   sudo install -m 644 ampel.py /opt/icinga-ampel/
   sudo install -m 644 icinga_ampel/*.py /opt/icinga-ampel/icinga_ampel/
   sudo install -m 644 icinga-ampel.service /etc/systemd/system/
   ```

## Configuration

With the Debian or Fedora package, the directory and `config.ini` already exist: start at step 3.

1. Create the configuration directory.

   ```
   sudo install -d -o root -g icinga-ampel -m 750 /etc/icinga-ampel
   ```

2. On the first installation only, copy the configuration template from the project folder. This overwrites an existing file.

   ```
   sudo install -o root -g icinga-ampel -m 640 config.ini /etc/icinga-ampel/config.ini
   ```

3. Install the CA certificate. Run this in the directory you copied it to.

   ```
   sudo install -o root -g icinga-ampel -m 640 ca.crt /etc/icinga-ampel/ca.crt
   ```

4. Test the connection from the Pi. Replace `<server>` with the name in the server's certificate. You are asked for the password, and the answer should list your hosts.

   ```
   sudo curl --cacert /etc/icinga-ampel/ca.crt -u icinga-ampel "https://<server>:5665/v1/objects/hosts?attrs=name"
   ```

5. Edit the file with `sudo nano /etc/icinga-ampel/config.ini`.

   | Section and setting | Value |
   | --- | --- |
   | `[icinga] url` | `https://<server>:5665` |
   | `[icinga] user` | The API user created on the server |
   | `[icinga] password` | Its password |
   | `[icinga] ca_file` | `/etc/icinga-ampel/ca.crt` |
   | `[light] command` | `clewarecontrol` |
   | `[service] poll_interval` | 1 to 15 seconds |

6. Start the service now and at every boot.

   ```
   sudo systemctl daemon-reload
   sudo systemctl enable --now icinga-ampel
   ```

After a later change to the file, restart the service.

```
sudo systemctl restart icinga-ampel
```

## Legend card

Print `LEGEND-CARD-icinga2-usb-ampel.html` on A5 (in the project folder, or in `/usr/share/doc/icinga-ampel/` with a package), write the name of the Raspberry Pi on it and put it next to the light.

## What the signals mean

If there is more than one problem, the light shows the most severe one. Only states that Icinga2 has confirmed count.

| Light | Meaning | What to do |
| --- | --- | --- |
| Red | A service is CRITICAL or a host is DOWN, and nobody has acknowledged it or set a downtime | Act now |
| Red and yellow | A CRITICAL or DOWN problem is acknowledged or in an active downtime, and there is no new one | It is known or planned |
| Yellow | A service is WARNING or UNKNOWN, or something has never been checked | Look when you can |
| Green | Icinga2 reports none of the above | Nothing |
| Off | The state is unknown | See Troubleshooting |

Services on a DOWN host that is acknowledged or in downtime count the same way as the host.

Limits to keep in mind:

- A new Warning is not visible while the light is red, or red and yellow.
- If the Raspberry Pi freezes, the light may keep its last colour.
- If an agent stops reporting or a check is disabled, an old OK can remain and the light can stay green.
- Nobody is alerted while the room is empty.

## Test mode

The test mode lights every signal, so you can spot a dead lamp. Run it from time to time.

1. Stop the service.

   ```
   sudo systemctl stop icinga-ampel
   ```

2. Run the test mode. It prints the name of each signal while it is lit.

   ```
   sudo -u icinga-ampel python3 /usr/share/icinga-ampel/ampel.py --test   # Debian or Fedora package
   sudo -u icinga-ampel python3 /opt/icinga-ampel/ampel.py --test         # manual installation
   ```

3. Check that the lamps match the printed names: red, yellow, green, and red with yellow.
4. Start the service again. Without this step the light stays off.

   ```
   sudo systemctl start icinga-ampel
   ```

## Log

The log names the hosts and services behind each colour, says why the light went off and records errors.

```
sudo journalctl -u icinga-ampel -n 50
```

To watch new entries as they arrive, use `sudo journalctl -u icinga-ampel -f`. Depending on the journal settings of the Pi, entries may not survive a reboot.

## Troubleshooting

Start with the log and the service status (`sudo systemctl status icinga-ampel`).

| Symptom | Possible cause | What to check |
| --- | --- | --- |
| Off | The service is not running | Service status, then start it |
| Off | No successful update for 120 seconds | Network, Icinga2 running, password, certificate expiry and server name |
| Off | Icinga2 has run no checks for 10 minutes | The Icinga2 server, and the clocks on both machines |
| Off | The log shows `HTTP Error 404` | The API user can read hosts and services, and both exist |
| Off | The Pi's clock is not synchronised | `timedatectl` |
| Off | Icinga2 returns no hosts or services | Permissions of the API user |
| Off | The light or the Pi has no power or connection | Cable and power |
| One lamp never lights | Dead lamp or failed command | Run the test mode, then read the log |
| Light not found | USB connection or device rule | `sudo clewarecontrol -l`, then the same as `icinga-ampel`. If only the latter fails, check the device rule `60-icinga-ampel.rules` (in `/usr/lib/udev/rules.d/` or `/lib/udev/rules.d/` with a package, in `/etc/udev/rules.d/` after a manual installation) and replug the light |
| Always yellow | UNKNOWN, never-checked or noisy checks | The log names them; fix them in Icinga2 |
| Does not match Icinga2 | State not yet confirmed, or an old result | Wait for confirmation; check when the object was last checked |

## Uninstall

With the Debian package:

```
sudo apt remove icinga-ampel    # keeps config.ini
sudo apt purge icinga-ampel     # also deletes config.ini
sudo rm /etc/apt/sources.list.d/icinga-ampel.list /etc/apt/keyrings/icinga-ampel.asc
```

Removing the package stops the service first. Files you added to `/etc/icinga-ampel/`, such as `ca.crt`, and the `icinga-ampel` user are kept.

With the Fedora package:

```
sudo dnf remove icinga-ampel
sudo rm /etc/yum.repos.d/icinga-ampel.repo
```

This stops the service first. A `config.ini` that you changed is kept as `config.ini.rpmsave`; delete it if you no longer need it, because it holds the API password. `ca.crt` and the `icinga-ampel` user are kept too.

There are no uninstall instructions for a manual installation.
