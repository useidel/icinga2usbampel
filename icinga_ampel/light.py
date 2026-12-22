# SPDX-License-Identifier: GPL-3.0-or-later
"""Switch the Cleware traffic light with clewarecontrol."""

from __future__ import annotations

import subprocess

from . import rules

TIMEOUT = 5  # seconds

# Assumption to verify on the device: switch numbers of the lamps.
CHANNELS = {"red": 0, "yellow": 1, "green": 2}

LAMPS = {
    rules.OFF: (),
    rules.GREEN: ("green",),
    rules.YELLOW: ("yellow",),
    rules.RED_YELLOW: ("red", "yellow"),
    rules.RED: ("red",),
}


class LightError(Exception):
    pass


class Light:
    def __init__(self, command: str = "clewarecontrol", run=subprocess.run):
        self.command = command
        self.run = run

    def set(self, signal: str) -> None:
        """Send the state of all three lamps.

        Every lamp is tried even if one fails, so "off" gets as far as it can.
        """
        lit = LAMPS[signal]
        errors = []
        # Switch lamps off before switching others on.
        for lamp in sorted(CHANNELS, key=lambda name: name in lit):
            args = [self.command, "-as", str(CHANNELS[lamp]), "1" if lamp in lit else "0"]
            try:
                done = self.run(args, capture_output=True, text=True, timeout=TIMEOUT)
            except (OSError, subprocess.TimeoutExpired) as error:
                errors.append(f"{lamp}: {error}")
                continue
            if done.returncode != 0:
                errors.append(f"{lamp}: exit {done.returncode} {done.stderr.strip()}")
        if errors:
            raise LightError("; ".join(errors))
