#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Icinga2 USB-Ampel: run the service, turn the lamps off or test them."""

from __future__ import annotations

import argparse
import logging
import signal
import subprocess
import sys
import time

from icinga_ampel import config, rules
from icinga_ampel.icinga import Icinga, tls_context
from icinga_ampel.light import Light, LightError
from icinga_ampel.service import Service, Stop

SERVICE_NAME = "icinga-ampel"
TEST_SECONDS = 2


def service_is_running() -> bool:
    try:
        done = subprocess.run(["systemctl", "is-active", "--quiet", SERVICE_NAME], timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def test_lamps(light: Light) -> None:
    # Leave through "finally" on Ctrl+C, a kill or a closed terminal as well.
    endings = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    for number in endings:
        signal.signal(number, lambda *_: sys.exit(1))
    try:
        for name in (rules.RED, rules.YELLOW, rules.GREEN, rules.RED_YELLOW):
            print(name, flush=True)
            light.set(name)
            time.sleep(TEST_SECONDS)
    finally:
        for number in endings:
            signal.signal(number, signal.SIG_IGN)
        light.set(rules.OFF)
    print(rules.OFF)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=config.DEFAULT_PATH)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--off", action="store_true", help="turn all lamps off and exit")
    mode.add_argument("--test", action="store_true", help="light every signal once")
    args = parser.parse_args()
    # systemd adds the time to each line in the journal.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        if args.off:
            # Runs after every end of the service, also after a crash or a kill.
            Light(config.light_command(args.config)).set(rules.OFF)
            logging.info("all lamps switched off")
            return 0
        if args.test:
            if service_is_running():
                print(f"Stop the service first: sudo systemctl stop {SERVICE_NAME}", file=sys.stderr)
                return 1
            test_lamps(Light(config.light_command(args.config)))
            return 0

        settings = config.load(args.config)
        client = Icinga(settings.url, settings.user, settings.password,
                        tls_context(settings.ca_file))
    except (config.ConfigError, LightError) as error:
        logging.error("%s", error)
        return 1
    except OSError as error:  # the CA file is missing or not a certificate
        logging.error("cannot load the CA certificate: %s", error)
        return 1

    stop = Stop()
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, stop.set)
    Service(client.fetch, Light(settings.command)).run(stop, settings.poll_interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())
