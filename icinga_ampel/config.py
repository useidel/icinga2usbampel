# SPDX-License-Identifier: GPL-3.0-or-later
"""Read config.ini."""

from __future__ import annotations

import configparser
import re
from typing import NamedTuple

DEFAULT_PATH = "/etc/icinga-ampel/config.ini"
DEFAULT_COMMAND = "clewarecontrol"
MAX_POLL_INTERVAL = 15  # seconds, protects the 30-second target


class Config(NamedTuple):
    url: str
    user: str
    password: str
    ca_file: str
    command: str
    poll_interval: int


class ConfigError(Exception):
    pass


def light_command(path: str) -> str:
    """Find the light command even if the rest of the file is broken.

    Turning the lamps off after a crash depends on it, so this does not parse
    the file as a whole.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            found = re.search(r"(?im)^[ \t]*command[ \t]*[=:][ \t]*(\S.*?)[ \t]*$", handle.read())
    except OSError:
        return DEFAULT_COMMAND
    return found.group(1) if found else DEFAULT_COMMAND


def load(path: str) -> Config:
    # No interpolation: a password may contain "%".
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with open(path, encoding="utf-8") as handle:
            parser.read_file(handle)
        config = Config(
            url=parser["icinga"]["url"],
            user=parser["icinga"]["user"],
            password=parser["icinga"]["password"],
            ca_file=parser["icinga"]["ca_file"],
            command=parser.get("light", "command", fallback=DEFAULT_COMMAND),
            poll_interval=_interval(path, parser),
        )
    except KeyError as error:
        raise ConfigError(f"{path}: missing section or setting {error}") from None
    except OSError as error:
        raise ConfigError(f"{path}: cannot read ({error.strerror})") from None
    except UnicodeDecodeError:
        raise ConfigError(f"{path}: is not valid UTF-8") from None
    except configparser.Error as error:
        # Never show the error itself: it can quote a line with the password.
        raise ConfigError(f"{path}: syntax error{_line(error)}") from None

    if not config.url.startswith("https://"):
        raise ConfigError(f"{path}: url must start with https://")
    return config


def _interval(path: str, parser: configparser.ConfigParser) -> int:
    try:
        seconds = parser.getint("service", "poll_interval", fallback=MAX_POLL_INTERVAL)
    except ValueError:
        seconds = 0
    if not 1 <= seconds <= MAX_POLL_INTERVAL:
        raise ConfigError(
            f"{path}: poll_interval must be a whole number from 1 to {MAX_POLL_INTERVAL}")
    return seconds


def _line(error: configparser.Error) -> str:
    number = getattr(error, "lineno", None)
    if number is None and getattr(error, "errors", None):
        number = error.errors[0][0]
    return f" in line {number}" if number else ""
