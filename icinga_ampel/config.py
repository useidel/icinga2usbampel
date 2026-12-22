# SPDX-License-Identifier: GPL-3.0-or-later
"""Read config.ini."""

from __future__ import annotations

import configparser
from typing import NamedTuple

DEFAULT_PATH = "/etc/icinga-ampel/config.ini"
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
            command=parser.get("light", "command", fallback="clewarecontrol"),
            poll_interval=parser.getint("service", "poll_interval", fallback=MAX_POLL_INTERVAL),
        )
    except KeyError as error:
        raise ConfigError(f"{path}: missing section or setting {error}") from None
    except (OSError, configparser.Error, ValueError) as error:
        # configparser errors can quote the file, which holds the password.
        detail = error.strerror if isinstance(error, OSError) else type(error).__name__
        raise ConfigError(f"{path}: cannot read ({detail})") from None

    if not config.url.startswith("https://"):
        raise ConfigError(f"{path}: url must start with https://")
    if not 1 <= config.poll_interval <= MAX_POLL_INTERVAL:
        raise ConfigError(f"{path}: poll_interval must be 1 to {MAX_POLL_INTERVAL}")
    return config
