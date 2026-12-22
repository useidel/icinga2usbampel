# SPDX-License-Identifier: GPL-3.0-or-later
"""The polling loop."""

from __future__ import annotations

import http.client
import logging
import os
import socket
import subprocess
import threading
import time

from . import rules
from .light import LightError

log = logging.getLogger("icinga-ampel")

# F11: off after this long without a successful update.
STALE_AFTER = 120
STALE_REASON = "no successful update for 120 seconds"


def notify(message: str) -> None:
    """Tell systemd that the service is ready or still working."""
    address = os.environ.get("NOTIFY_SOCKET")
    if not address:
        return
    if address.startswith("@"):
        address = "\0" + address[1:]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.sendto(message.encode(), address)


def clock_synchronised() -> bool:
    try:
        done = subprocess.run(
            ["timedatectl", "show", "--property=NTPSynchronized", "--value"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.stdout.strip() == "yes"


class Service:
    def __init__(self, fetch, light, clock_ok=clock_synchronised,
                 wall=time.time, monotonic=time.monotonic):
        self.fetch = fetch
        self.light = light
        self.clock_ok = clock_ok
        self.wall = wall
        self.monotonic = monotonic
        self.synchronised = False
        self.result = rules.Result(rules.OFF, reason="waiting for the first data")
        self.last_success = None
        self.logged = None
        self.fetch_error = None
        self.light_error = None

    def step(self) -> None:
        """One poll: read, decide, send the whole signal, log changes."""
        self.result = self._read()
        self._publish()

    def expire(self) -> None:
        """Turn off when the data goes stale between two polls (F11)."""
        self.result = rules.Result(rules.OFF, reason=STALE_REASON)
        self._publish()

    def stale_at(self):
        """When the signal now shown goes stale, or None if the light is off."""
        if self.last_success is None or self.result.signal == rules.OFF:
            return None
        return self.last_success + STALE_AFTER

    def _publish(self) -> None:
        self._send()
        if self.result != self.logged:
            self._log_change()
            self.logged = self.result

    def _read(self) -> rules.Result:
        if not self.synchronised:
            self.synchronised = self.clock_ok()
            if not self.synchronised:
                return rules.Result(rules.OFF, reason="the clock is not synchronised")
        try:
            hosts, services = self.fetch()
            result = rules.evaluate(hosts, services, self.wall())
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as error:
            message = f"{type(error).__name__}: {error}"
            if message != self.fetch_error:
                log.error("cannot read from Icinga2: %s", message)
                self.fetch_error = message
            if self.last_success is None:
                return rules.Result(rules.OFF, reason="no data from Icinga2 yet")
            if self.monotonic() - self.last_success >= STALE_AFTER:
                return rules.Result(rules.OFF, reason=STALE_REASON)
            return self.result  # keep the last signal for now
        if self.fetch_error:
            log.info("reading from Icinga2 works again")
            self.fetch_error = None
        self.last_success = self.monotonic()
        return result

    def _send(self) -> None:
        # Sent on every poll, which also repairs a replugged light (F14).
        try:
            self.light.set(self.result.signal)
        except LightError as error:
            if str(error) != self.light_error:
                log.error("cannot control the light: %s", error)
                self.light_error = str(error)
            return
        if self.light_error:
            log.info("the light can be controlled again")
            self.light_error = None

    def _log_change(self) -> None:
        if self.result.signal == rules.OFF:
            log.info("light off: %s", self.result.reason)
        elif self.result.causes:
            log.info("light %s: %s", self.result.signal, ", ".join(self.result.causes))
        else:
            log.info("light %s", self.result.signal)

    def run(self, stop: threading.Event, interval: float) -> None:
        """Poll until `stop` is set. The light is off before and after."""
        self._off()
        notify("READY=1")
        try:
            while not stop.is_set():
                started = self.monotonic()
                notify("WATCHDOG=1")
                self.step()
                self._wait(stop, started + interval)  # measured from start to start
        finally:
            why = "the service is stopping" if stop.is_set() else "the service failed"
            log.info("light off: %s", why)
            self._off()

    def _wait(self, stop: threading.Event, next_poll: float) -> None:
        stale_at = self.stale_at()
        if stale_at is not None and stale_at < next_poll:
            if stop.wait(max(0.0, stale_at - self.monotonic())):
                return
            self.expire()
        stop.wait(max(0.0, next_poll - self.monotonic()))

    def _off(self) -> None:
        try:
            self.light.set(rules.OFF)
        except LightError as error:
            log.error("cannot turn the light off: %s", error)
