# Product requirements: Icinga2 USB-Ampel

Dec 22, 2026 · Udo Seidel

Version 1.1 of the requirements, final.

Design choices are recorded separately: [Design note](DESIGN-icinga2-usb-ampel.md)

The user documentation (F15) is in draft: [User guide](USER-GUIDE-icinga2-usb-ampel.md)

## Problem and users

A person monitoring with Icinga2 needs a visible signal when any monitored host or service is in a warning or alert state. They should not have to open a dashboard or inbox to find out.

**Users:** internal only. The light serves the people in the room where it stands; no one outside that room needs to see it. It is accepted that nobody is alerted while the room is empty.

## Goals, non-goals and success metrics

**Goal:** a USB light that always shows the worst confirmed Icinga2 state, without anyone having to check a screen.

**Non-goals for version 1:**

- Showing which host or service has the problem
- Acknowledging or changing anything in Icinga2
- Sound, email or chat notifications
- A web or graphical interface
- Driving several lights or monitoring several Icinga2 instances

| Success metric | Target |
| --- | --- |
| Time from Icinga2 confirming a state change to the light changing | 30 seconds or less |
| Unattended running without a restart | 30 days |
| False green (light green while Icinga2 reports a problem or data is stale) | 0 cases beyond the allowed delays (30 seconds, and the limits in F11), except in accepted risks |

## User stories and functional requirements

- As an administrator, I see red when something is critical or down, so I act at once.
- As an administrator, I see yellow when something needs attention, so I can plan the fix.
- As an administrator, I see the light go off when it has lost contact with Icinga2, so I never trust a stale green.

When there is more than one problem, the most severe state wins: the highest matching row decides the light. A single matching host or service is enough. While a host is DOWN and acknowledged, its services count as acknowledged too. While a DOWN host is in an active downtime, its services count as in downtime too.

| Priority | Condition | Light |
| --- | --- | --- |
| 1 | No data yet since startup, no hosts or services returned, or data stale as defined in F11 | Off |
| 2 | Any service CRITICAL or host DOWN, neither acknowledged nor in a currently active downtime | Red |
| 3 | Any service CRITICAL or host DOWN, acknowledged or in a currently active downtime | Red and yellow together |
| 4 | Any service WARNING or UNKNOWN, or any host or service pending | Yellow |
| 5 | Everything else | Green |

| ID | Requirement | Priority |
| --- | --- | --- |
| F1 | Read the states of all monitored hosts and services from the Icinga2 REST API | Must |
| F2 | Set the USB light according to the mapping above | Must |
| F3 | Count only confirmed (hard) states, so brief glitches do not switch the light | Must |
| F4 | Detect acknowledgements and currently active downtimes | Must |
| F5 | Configure API address, credentials and polling interval (at most 15 seconds) in a file | Must |
| F6 | Start automatically at boot and reconnect after failures | Must |
| F8 | Offer a test mode that cycles through all light states | Should |
| F10 | Do not leave any colour lit if the service stops, crashes or hangs, or the Raspberry Pi shuts down | Must |
| F11 | Treat data as stale after 120 seconds without a successful update from Icinga2 (including failed logins), or when Icinga2 has run no checks at all for 10 minutes (check intervals must be shorter than this) | Must |
| F12 | Provide a legend card next to the light that explains each signal, including off, and says where to find the log | Should |
| F13 | Whenever the colour or the set of problems behind it changes, log all hosts and services behind the current colour, and why the light went off | Should |
| F14 | Restore the correct signal after the light is unplugged and plugged back in | Must |
| F15 | Provide user documentation that covers the meaning of each signal, installation, configuration, the test mode, the log and troubleshooting | Must |

## Non-functional requirements and constraints

- **Platform:** runs as a background service on a Raspberry Pi with Raspbian OS.
- **Security:** uses a read-only Icinga2 API user, verifies the TLS certificate and keeps the password in a file only the service can read. That user must be able to read all hosts and services.
- **Load:** polls every 15 seconds by default, which fits the 30-second target.
- **Privileges:** runs without root; a device rule grants access to the USB light.
- **Diagnostics:** logs state changes and errors to the system journal.
- **Packaging:** the final software is easy to package, install and uninstall: only a single file needs to be copied to the Raspberry Pi.
- **Hardware:** USB traffic light from Cleware GmbH. Red and yellow must be able to light at the same time (verified by testing).

## Milestones, risks and open questions

Milestones run in this order; there is no fixed deadline.

1. **Light control:** every colour can be switched on and off from the computer, and it is confirmed that F10 can be met.
2. **Icinga2 connection:** the worst confirmed state is read and printed correctly.
3. **First release:** all Must requirements work together as a service, including tests of F10 and F11.
4. **Hardening:** the light runs 30 days unattended.

| Risk | Mitigation |
| --- | --- |
| A colour stays lit when the Raspberry Pi freezes | Accepted: the light may keep its last colour; F10 does not cover a freeze |
| A dead lamp or loose cable goes unnoticed | Run the test mode (F8) from time to time |
| A long-acknowledged Critical hides new Warnings | Accepted: the most severe state wins |
| Constant yellow leads people to ignore the light | Fix noisy or never-run checks in Icinga2 |
| An expired certificate or changed password turns the light off without explanation | Log the reason (F13) and point to the log on the legend card (F12) |
| A silent agent, disabled check or missing passive result keeps an old OK, so the light stays green | Accepted: rely on Icinga2 to flag it |

**Open questions**

None at present.
