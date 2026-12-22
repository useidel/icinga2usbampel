# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only access to the Icinga2 REST API."""

from __future__ import annotations

import base64
import json
import ssl
import urllib.parse
import urllib.request

TIMEOUT = 5  # seconds

ATTRS = (
    "state",
    "state_type",
    "last_hard_state",
    "acknowledgement",
    "downtime_depth",
    "last_check",
    "last_check_result",
)
HOST_JOINS = (
    "host.state",
    "host.state_type",
    "host.last_hard_state",
    "host.acknowledgement",
    "host.downtime_depth",
)


def tls_context(ca_file: str) -> ssl.SSLContext:
    """Verify the certificate chain and the server name against the given CA."""
    context = ssl.create_default_context(cafile=ca_file)
    # Python 3.13 added strict RFC 5280 checks that older private CAs can fail.
    # This removes only those extra checks, not the verification itself.
    context.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return context


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would send the password on to wherever a redirect points."""

    def redirect_request(self, *args, **kwargs):
        return None  # the 3xx then raises HTTPError: a failed poll


class Icinga:
    def __init__(self, url: str, user: str, password: str, context=None):
        self.url = url.rstrip("/")
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        self.headers = {"Authorization": "Basic " + token, "Accept": "application/json"}
        handlers = [NoRedirect()]
        if context is not None:
            handlers.append(urllib.request.HTTPSHandler(context=context))
        self.opener = urllib.request.build_opener(*handlers)

    def fetch(self):
        """Return (hosts, services). Raises OSError or ValueError on failure."""
        hosts = self._query("hosts", ())
        services = self._query("services", HOST_JOINS)
        return hosts, services

    def _query(self, kind: str, joins) -> list:
        params = [("attrs", a) for a in ATTRS] + [("joins", j) for j in joins]
        request = urllib.request.Request(
            f"{self.url}/v1/objects/{kind}?{urllib.parse.urlencode(params)}",
            headers=self.headers,
        )
        # Any error, 404 included, is a failed poll: never read it as "no problems".
        with self.opener.open(request, timeout=TIMEOUT) as reply:
            body = json.load(reply)
        return body["results"]
