# SPDX-License-Identifier: GPL-3.0-or-later
"""The colour table of the PRD. No input or output happens here."""

from __future__ import annotations

from typing import NamedTuple, Optional, Tuple

OFF = "off"
GREEN = "green"
YELLOW = "yellow"
RED_YELLOW = "red+yellow"
RED = "red"

# Higher wins.
_SEVERITY = {GREEN: 0, YELLOW: 1, RED_YELLOW: 2, RED: 3}

# F11: no check run at all for this long means the data is stale.
CHECKS_STOPPED_AFTER = 600


class Result(NamedTuple):
    signal: str
    causes: Tuple[str, ...] = ()  # hosts and services behind the signal
    reason: Optional[str] = None  # why the light is off


def evaluate(hosts: list, services: list, now: float) -> Result:
    """Turn the Icinga2 host and service objects into one signal.

    `now` is the wall clock time as a UNIX timestamp.
    """
    if not hosts and not services:
        return Result(OFF, reason="Icinga2 returned no hosts or services")

    newest = max((o["attrs"].get("last_check") or 0) for o in hosts + services)
    if now - newest > CHECKS_STOPPED_AFTER:
        return Result(OFF, reason="Icinga2 has run no checks for 10 minutes")

    worst = GREEN
    causes = []
    for level, name in [_host(h) for h in hosts] + [_service(s) for s in services]:
        if _SEVERITY[level] > _SEVERITY[worst]:
            worst, causes = level, [name]
        elif level == worst and level != GREEN:
            causes.append(name)
    return Result(worst, tuple(sorted(causes)))


def _confirmed_state(attrs: dict) -> int:
    """F3: a soft state (state_type 0) does not count yet."""
    if attrs["state_type"] == 1:
        return int(attrs["state"])
    return int(attrs["last_hard_state"])


def _pending(attrs: dict) -> bool:
    # Assumption to verify: a never-checked object has no check result.
    return attrs.get("last_check_result") is None


def _host(host: dict):
    attrs, name = host["attrs"], host["name"]
    if _pending(attrs):
        return YELLOW, name + " (pending)"
    if _confirmed_state(attrs) == 0:
        return GREEN, name
    handled = attrs["acknowledgement"] != 0 or attrs["downtime_depth"] > 0
    return (RED_YELLOW if handled else RED), name + " (DOWN)"


def _service(service: dict):
    attrs, name = service["attrs"], service["name"]
    if _pending(attrs):
        return YELLOW, name + " (pending)"
    state = _confirmed_state(attrs)
    if state == 0:
        return GREEN, name
    if state != 2:
        return YELLOW, name + (" (WARNING)" if state == 1 else " (UNKNOWN)")

    handled = attrs["acknowledgement"] != 0 or attrs["downtime_depth"] > 0
    # A DOWN host that is acknowledged or in downtime covers its services.
    host = service["joins"]["host"]
    if _confirmed_state(host) != 0:
        handled = handled or host["acknowledgement"] != 0 or host["downtime_depth"] > 0
    return (RED_YELLOW if handled else RED), name + " (CRITICAL)"
