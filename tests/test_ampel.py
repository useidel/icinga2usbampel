# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from the project folder: python3 -m unittest discover -s tests -t ."""

from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from icinga_ampel import config, icinga, rules
from icinga_ampel.icinga import Icinga
from icinga_ampel.light import Light, LightError
from icinga_ampel.service import Service, Stop

NOW = 1_000_000.0
logging.disable(logging.CRITICAL)


def attrs(state=0, soft=False, last_hard=0, ack=0, downtime=0, age=30, pending=False):
    return {
        "state": state,
        "state_type": 0 if soft else 1,
        "last_hard_state": last_hard,
        "acknowledgement": ack,
        "downtime_depth": downtime,
        "last_check": -1 if pending else NOW - age,
        "last_check_result": None if pending else {"exit_status": state},
    }


def host(name="web", **kw):
    return {"name": name, "attrs": attrs(**kw)}


def service(name="web!http", on=None, **kw):
    return {"name": name, "attrs": attrs(**kw), "joins": {"host": attrs(**(on or {}))}}


def signal_for(*services, hosts=None):
    return rules.evaluate([host()] if hosts is None else hosts, list(services), NOW).signal


class ColourTableTest(unittest.TestCase):
    def test_all_ok_is_green(self):
        self.assertEqual(signal_for(service()), rules.GREEN)

    def test_critical_and_down_are_red(self):
        self.assertEqual(signal_for(service(state=2)), rules.RED)
        self.assertEqual(signal_for(hosts=[host(state=1)]), rules.RED)

    def test_acknowledged_or_in_downtime_is_red_and_yellow(self):
        for handled in ({"ack": 1}, {"ack": 2}, {"downtime": 1}):
            self.assertEqual(signal_for(service(state=2, **handled)), rules.RED_YELLOW)
            self.assertEqual(signal_for(hosts=[host(state=1, **handled)]), rules.RED_YELLOW)

    def test_warning_unknown_and_pending_are_yellow(self):
        for item in (service(state=1), service(state=3), service(pending=True),
                     service(state=1, ack=1), service(state=1, downtime=1)):
            self.assertEqual(signal_for(item, service("web!ok")), rules.YELLOW)
        self.assertEqual(signal_for(hosts=[host(pending=True), host("db")]), rules.YELLOW)

    def test_most_severe_wins(self):
        handled = service("web!a", state=2, ack=1)
        warning = service("web!b", state=1)
        critical = service("web!c", state=2)
        self.assertEqual(signal_for(warning, handled), rules.RED_YELLOW)
        self.assertEqual(signal_for(warning, handled, critical), rules.RED)

    def test_causes_are_those_behind_the_signal(self):
        result = rules.evaluate(
            [host()],
            [service("web!b", state=2), service("web!a", state=2), service("web!c", state=1)],
            NOW,
        )
        self.assertEqual(result.causes, ("web!a (CRITICAL)", "web!b (CRITICAL)"))

    def test_soft_state_does_not_count(self):
        self.assertEqual(signal_for(service(state=2, soft=True, last_hard=0)), rules.GREEN)
        self.assertEqual(signal_for(service(state=0, soft=True, last_hard=2)), rules.RED)

    def test_handled_down_host_covers_its_services(self):
        for how in ({"ack": 1}, {"downtime": 1}):
            down = {"state": 1, **how}
            result = signal_for(service(state=2, on=down), hosts=[host(**down)])
            self.assertEqual(result, rules.RED_YELLOW)

    def test_unhandled_down_host_stays_red(self):
        down = {"state": 1}
        self.assertEqual(signal_for(service(state=2, on=down), hosts=[host(**down)]), rules.RED)

    def test_acknowledged_host_that_is_up_covers_nothing(self):
        self.assertEqual(signal_for(service(state=2, on={"ack": 1})), rules.RED)

    def test_empty_answer_is_off(self):
        self.assertEqual(rules.evaluate([], [], NOW).signal, rules.OFF)

    def test_no_checks_for_ten_minutes_is_off(self):
        self.assertEqual(signal_for(service(age=601), hosts=[host(age=601)]), rules.OFF)
        self.assertEqual(signal_for(service(age=599), hosts=[host(age=601)]), rules.GREEN)


class FakeLight:
    def __init__(self):
        self.sent = []

    def set(self, value):
        self.sent.append(value)


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.time = 0.0
        self.fail = False
        self.synced = True
        self.light = FakeLight()
        self.service = Service(self.fetch, self.light, clock_ok=lambda: self.synced,
                               wall=lambda: NOW, monotonic=lambda: self.time)

    def fetch(self):
        if self.fail:
            raise OSError("connection refused")
        return [host()], [service(state=2)]

    def step(self, at):
        self.time = at
        self.service.step()
        return self.light.sent[-1]

    def test_off_until_the_first_data(self):
        self.fail = True
        self.assertEqual(self.step(0), rules.OFF)

    def test_off_until_the_clock_is_synchronised(self):
        self.synced = False
        self.assertEqual(self.step(0), rules.OFF)
        self.synced = True
        self.assertEqual(self.step(15), rules.RED)

    def test_keeps_the_signal_for_120_seconds_then_turns_off(self):
        self.step(0)
        self.fail = True
        self.assertEqual(self.step(119), rules.RED)
        self.assertEqual(self.step(120), rules.OFF)
        self.fail = False
        self.assertEqual(self.step(135), rules.RED)

    def test_turns_off_between_polls_when_data_goes_stale(self):
        self.step(0)
        self.fail = True
        self.step(110)
        test = self

        class Stop:
            waits = []

            def wait(self, seconds):
                self.waits.append(seconds)
                test.time += seconds
                return False

        self.service._wait(Stop(), 125)
        self.assertEqual(Stop.waits, [10, 5])
        self.assertEqual(self.light.sent[-1], rules.OFF)

    def test_logs_why_the_light_goes_off_on_stop(self):
        stop = threading.Event()
        stop.set()
        logging.disable(logging.NOTSET)
        self.addCleanup(logging.disable, logging.CRITICAL)
        with self.assertLogs("icinga-ampel", "INFO") as logs:
            self.service.run(stop, 15)
        self.assertIn("light off: the service is stopping", logs.output[-1])

    def test_resends_on_every_poll(self):
        self.step(0)
        self.step(15)
        self.assertEqual(self.light.sent, [rules.RED, rules.RED])

    def test_off_when_stopped_or_crashed(self):
        stop = threading.Event()
        self.service.step = lambda: 1 / 0
        with self.assertRaises(ZeroDivisionError):
            self.service.run(stop, 15)
        self.assertEqual(self.light.sent, [rules.OFF, rules.OFF])


    def test_a_malformed_reply_is_a_failed_poll(self):
        for hosts in ([{"name": "web", "attrs": None}], ["web"], None, 5):
            self.service.fetch = lambda: (hosts, [])
            self.assertEqual(self.step(0), rules.OFF)


class StopTest(unittest.TestCase):
    def test_a_signal_ends_the_wait(self):
        stop = Stop()
        self.addCleanup(signal.signal, signal.SIGALRM, signal.getsignal(signal.SIGALRM))
        signal.signal(signal.SIGALRM, stop.set)
        signal.setitimer(signal.ITIMER_REAL, 0.05)
        self.assertTrue(stop.wait(10))
        self.assertTrue(stop.wait(10))  # and stays set

    def test_times_out_when_not_set(self):
        self.assertFalse(Stop().wait(0.01))


class LightTest(unittest.TestCase):
    def run_with(self, returncode):
        self.calls = []

        def run(args, **kw):
            self.calls.append(args[1:])
            return subprocess.CompletedProcess(args, returncode, "", "no device")

        return Light(run=run)

    def test_red_and_yellow(self):
        self.run_with(0).set(rules.RED_YELLOW)
        self.assertEqual(self.calls, [["-as", "2", "0"], ["-as", "0", "1"], ["-as", "1", "1"]])

    def test_a_failure_still_tries_every_lamp(self):
        with self.assertRaises(LightError):
            self.run_with(1).set(rules.OFF)
        self.assertEqual(len(self.calls), 3)


class ConfigTest(unittest.TestCase):
    def load(self, text):
        with tempfile.NamedTemporaryFile("w", delete=False) as handle:
            handle.write(text)
        self.addCleanup(os.unlink, handle.name)
        return config.load(handle.name)

    def test_the_shipped_file_is_valid(self):
        path = os.path.join(os.path.dirname(__file__), "..", "config.ini")
        self.assertEqual(config.load(path).poll_interval, 15)

    def test_rejects_bad_settings(self):
        base = "[icinga]\nurl={}\nuser=u\npassword=p%x\nca_file=c\n[service]\npoll_interval={}\n"
        self.assertEqual(self.load(base.format("https://a", 10)).password, "p%x")
        for url, interval in (("http://a", 10), ("https://a", 16), ("https://a", 0)):
            with self.assertRaises(config.ConfigError):
                self.load(base.format(url, interval))

    def test_errors_do_not_show_the_password(self):
        for text in ("password = top-secret\n", "[icinga]\ntop-secret\n"):
            with self.assertRaises(config.ConfigError) as caught:
                self.load(text)
            self.assertNotIn("top-secret", str(caught.exception))

    def test_errors_say_what_is_wrong(self):
        good = "[icinga]\nurl=https://a\nuser=u\npassword=p\nca_file=c\n[service]\n"
        for text, expected in (
            (good + "poll_interval=abc\n", "poll_interval must be a whole number"),
            (good + "nonsense\n", "syntax error in line 7"),
            ("[icinga]\nuser=u\n", "url"),
        ):
            with self.assertRaises(config.ConfigError) as caught:
                self.load(text)
            self.assertIn(expected, str(caught.exception))


class ApiTest(unittest.TestCase):
    def test_queries_hosts_and_services(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((urllib.parse.urlsplit(self.path), dict(self.headers)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"results": []}).encode())

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        Icinga(f"http://127.0.0.1:{server.server_port}", "u", "p").fetch()

        self.assertEqual([url.path for url, _ in seen], ["/v1/objects/hosts", "/v1/objects/services"])
        query = urllib.parse.parse_qs(seen[1][0].query)
        self.assertIn("last_hard_state", query["attrs"])
        self.assertIn("host.downtime_depth", query["joins"])
        self.assertEqual(seen[0][1]["Accept"], "application/json")

    def test_a_trickling_reply_times_out_as_a_whole(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                try:
                    for byte in b'{"results": []}':
                        self.wfile.write(bytes([byte]))
                        time.sleep(0.1)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        with mock.patch.object(icinga, "TIMEOUT", 0.3), self.assertRaises(TimeoutError):
            Icinga(f"http://127.0.0.1:{server.server_port}", "u", "p").fetch()

    def test_does_not_follow_redirects(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        with self.assertRaises(OSError):
            Icinga(f"http://127.0.0.1:{server.server_port}", "u", "p").fetch()
        self.assertEqual(len(seen), 1)


if __name__ == "__main__":
    unittest.main()
