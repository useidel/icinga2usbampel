# SPDX-License-Identifier: GPL-3.0-or-later
"""The whole program against a fake HTTPS Icinga2 and fake system commands.

No light, Icinga2 or systemd is needed. openssl creates the test certificates.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import ampel

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def answer(kind: str) -> dict:
    ok = {"state": 0, "state_type": 1, "last_hard_state": 0, "acknowledgement": 0,
          "downtime_depth": 0, "last_check": time.time(), "last_check_result": {}}
    if kind == "hosts":
        return {"name": "web", "attrs": ok}
    critical = dict(ok, state=2, last_hard_state=2)
    return {"name": "web!http", "attrs": critical, "joins": {"host": ok}}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        kind = "hosts" if "/hosts" in self.path else "services"
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"results": [answer(kind)]}).encode())

    def log_message(self, *args):
        pass


class QuietServer(HTTPServer):
    def handle_error(self, request, client_address):
        pass  # a rejected certificate is expected in one test


@unittest.skipUnless(shutil.which("openssl"), "openssl is not installed")
class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self.script("clewarecontrol", f'echo "$2=$3" >> "{self.dir}/lamps.log"')
        self.script("timedatectl", "echo yes")
        self.certificate("server")
        self.certificate("other")

        server = QuietServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.path("server.pem"), self.path("server.key"))
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def path(self, name):
        return os.path.join(self.dir, name)

    def script(self, name, body):
        with open(self.path(name), "w") as handle:
            handle.write(f"#!/bin/sh\n{body}\n")
        os.chmod(self.path(name), 0o755)

    def certificate(self, name):
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-keyout", self.path(name + ".key"), "-out", self.path(name + ".pem"),
             "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"],
            check=True, capture_output=True,
        )

    def config(self, ca="server", host="localhost"):
        with open(self.path("config.ini"), "w") as handle:
            handle.write(
                f"[icinga]\nurl=https://{host}:{self.port}\nuser=u\npassword=p\n"
                f"ca_file={self.path(ca + '.pem')}\n"
                f"[light]\ncommand={self.path('clewarecontrol')}\n"
                "[service]\npoll_interval=1\n"
            )
        return self.path("config.ini")

    def lamps(self):
        with open(self.path("lamps.log")) as handle:
            return handle.read().split()

    def run_service(self, **config):
        """Start the service, let it poll, stop it. Return (log, systemd messages)."""
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as systemd:
            systemd.bind(self.path("notify"))
            env = dict(os.environ, NOTIFY_SOCKET=self.path("notify"),
                       PATH=self.dir + os.pathsep + os.environ["PATH"],
                       PYTHONDONTWRITEBYTECODE="1")
            process = subprocess.Popen(
                [sys.executable, os.path.join(PROJECT, "ampel.py"),
                 "--config", self.config(**config)],
                env=env, stderr=subprocess.PIPE, text=True,
            )
            self.addCleanup(process.kill)
            time.sleep(2.5)
            process.send_signal(signal.SIGTERM)
            _, log = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, log)
            systemd.setblocking(False)
            messages = []
            try:
                while True:
                    messages.append(systemd.recv(100).decode())
            except BlockingIOError:
                pass
        os.unlink(self.path("notify"))
        return log, messages

    def test_shows_red_and_turns_off_on_stop(self):
        log, messages = self.run_service()
        self.assertIn("light red: web!http (CRITICAL)", log)
        self.assertIn("light off: the service is stopping", log)
        self.assertIn("READY=1", messages)
        self.assertGreaterEqual(messages.count("WATCHDOG=1"), 2)
        self.assertIn("0=1", self.lamps())
        self.assertEqual(sorted(self.lamps()[-3:]), ["0=0", "1=0", "2=0"])

    def test_rejects_an_unknown_ca_and_a_wrong_server_name(self):
        for config in ({"ca": "other"}, {"host": "127.0.0.1"}):
            log, _ = self.run_service(**config)
            self.assertIn("CERTIFICATE_VERIFY_FAILED", log)
            self.assertNotIn("light red", log)
        self.assertNotIn("0=1", self.lamps())

    def test_test_mode_lights_every_signal(self):
        argv = ["ampel.py", "--test", "--config", self.config()]
        with mock.patch.object(sys, "argv", argv), mock.patch("time.sleep"), \
                mock.patch("signal.signal"), \
                mock.patch.object(ampel, "service_is_running", return_value=False), \
                mock.patch("builtins.print") as printed:
            self.assertEqual(ampel.main(), 0)
        names = [call.args[0] for call in printed.call_args_list]
        self.assertEqual(names, ["red", "yellow", "green", "red+yellow", "off"])

    def start(self, *args):
        self.script("systemctl", "exit 3")  # the service is not running
        env = dict(os.environ, PATH=self.dir + os.pathsep + os.environ["PATH"],
                   PYTHONDONTWRITEBYTECODE="1")
        process = subprocess.Popen(
            [sys.executable, os.path.join(PROJECT, "ampel.py"), *args],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(process.kill)
        return process

    def test_test_mode_turns_the_lamps_off_when_killed(self):
        for ending in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            process = self.start("--test", "--config", self.config())
            self.assertEqual(process.stdout.readline(), "red\n")
            time.sleep(0.5)
            process.send_signal(ending)
            process.communicate(timeout=10)
            self.assertIn("0=1", self.lamps())
            self.assertEqual(sorted(self.lamps()[-3:]), ["0=0", "1=0", "2=0"])
            os.unlink(self.path("lamps.log"))

    def test_off_uses_the_configured_command_despite_a_broken_file(self):
        self.script("custom", f'echo "$2=$3" >> "{self.dir}/lamps.log"')
        self.script("clewarecontrol", "exit 1")
        command = f"[light]\ncommand = {self.path('custom')}\n"
        for text in (command, command + "[service]\npoll_interval = abc\n",
                     "nonsense\n[icinga]\n" + command):
            with open(self.path("config.ini"), "w") as handle:
                handle.write(text)
            process = self.start("--off", "--config", self.path("config.ini"))
            _, log = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, log)
            self.assertEqual(sorted(self.lamps()), ["0=0", "1=0", "2=0"])
            os.unlink(self.path("lamps.log"))

    def test_stops_even_if_the_signal_hits_the_wait(self):
        # Send the signal at the worst moment: from inside the wait itself.
        code = (
            "import signal, sys, threading\n"
            "import ampel\n"
            "from icinga_ampel import service\n"
            "real = service.Service._wait\n"
            "def wait(self, stop, until):\n"
            "    lock = getattr(stop, '_cond', None) or threading.Lock()\n"
            "    with lock:\n"
            "        signal.raise_signal(signal.SIGTERM)\n"
            "    real(self, stop, until)\n"
            "service.Service._wait = wait\n"
            "sys.argv = ['ampel.py', '--config', sys.argv[1]]\n"
            "sys.exit(ampel.main())\n"
        )
        env = dict(os.environ, PATH=self.dir + os.pathsep + os.environ["PATH"],
                   PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([sys.executable, "-c", code, self.config()], cwd=PROJECT,
                              env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_test_mode_refuses_while_the_service_runs(self):
        argv = ["ampel.py", "--test", "--config", self.config()]
        with mock.patch.object(sys, "argv", argv), mock.patch("builtins.print"), \
                mock.patch.object(ampel, "service_is_running", return_value=True):
            self.assertEqual(ampel.main(), 1)
        self.assertFalse(os.path.exists(self.path("lamps.log")))
