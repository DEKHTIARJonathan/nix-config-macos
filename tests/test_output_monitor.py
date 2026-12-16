"""Run the flake's real nom against a fake Nix process with a controlled event stream."""

import json
import os
import re
import select
import subprocess
import tempfile
import termios
import time
import unittest
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures/determinate-events.json"
MONITOR = os.environ.get("NOM_TEST_BIN")
# The fake client is the only executable on PATH. Use stdin to advance a live
# build only after the monitor renders a frame, independent of machine speed.
CLIENT = r"""#!/bin/bash
case "$1" in
    eval) printf aarch64-darwin ;;
    build)
        [[ " $* " == *" --log-format internal-json "* ]] || exit 91
        while IFS= read -r event; do printf '%s\n' "$event" >&2; done
        printf 'build stdout\n'
        exit "$BUILD_STATUS" ;;
    *) exit 92 ;;
esac
"""


def encode(*events):
    return b"".join(
        (event if isinstance(event, str) else "@nix " + json.dumps(event)).encode()
        + b"\n"
        for event in events
    )


@unittest.skipUnless(MONITOR, "Patched nix-output-monitor is supplied by the Nix check")
class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = Path(tmp.name) / "nix"
        client.write_text(CLIENT)
        client.chmod(0o755)
        self.env = {
            "HOME": tmp.name,
            "PATH": tmp.name,
            "XDG_CACHE_HOME": tmp.name,
            "LANG": "en_US.UTF-8",
            "TERM": "xterm-256color",
            "BUILD_STATUS": "0",
        }
        self.command = [MONITOR, "build", ".#fixture"]

    def replay(self, *events, status=0):
        result = subprocess.run(
            self.command,
            env={**self.env, "BUILD_STATUS": str(status)},
            input=encode(*events),
            capture_output=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(result.returncode, status, result.stderr[-2000:])
        self.assertEqual(result.stdout, b"build stdout\n")
        return re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]", b"", result.stderr)

    def test_metadata_and_cache_copies_update_summary_without_log_spam(self):
        events = json.loads(FIXTURE.read_text())
        events[-1]["payload"]["nix.build.result"]["provenance"]["extra"] = "x" * 65536
        output = self.replay(*events)
        # Don't dump the entire large payload into CI if the parser regresses.
        for marker in (
            b"nix-output-monitor error",
            b"private-marker",
            b"nix.build.result",
            b"FileTransferAttempt",
            b"copying path",
        ):
            with self.subTest(marker=marker):
                self.assertEqual(output.count(marker), 0)
        self.assertIn(b"Downloads", output)
        # Only the two actual copies count, never the nested HTTP attempt.
        self.assertRegex(output.decode(), r"∑\D+0\D+2\D+0\D+Finished")

    def test_inbound_warnings_uploads_and_unrelated_activity_text_survive(self):
        copy = json.loads(FIXTURE.read_text())[0]
        path, cache, local = copy["fields"]
        output = self.replay(
            {**copy, "level": 1, "text": "transfer warning"},
            {**copy, "id": 2, "text": "uploading", "fields": [path, local, cache]},
            {"action": "start", "id": 3, "level": 3, "type": 102, "text": "realising"},
        )
        for message in (b"transfer warning", b"uploading", b"realising"):
            self.assertIn(message, output)

    def test_real_errors_and_exit_status_survive(self):
        for status in (1, 42):
            with self.subTest(status=status):
                output = self.replay(
                    {"action": "msg", "level": 1, "msg": "warning: retrying"},
                    {
                        "action": "result",
                        "id": 1,
                        "type": 101,
                        "fields": ["builder output"],
                    },
                    "curl: download failed",
                    {
                        "action": "msg",
                        "level": 0,
                        "msg": "error: hash mismatch\nspecified: sha256-old\ngot: sha256-new",
                    },
                    status=status,
                )
                for message in (
                    b"warning: retrying",
                    b"builder output",
                    b"curl: download failed",
                    b"error: hash mismatch",
                    b"specified: sha256-old",
                    b"got: sha256-new",
                ):
                    self.assertIn(message, output)

    def test_other_parser_failures_still_reported(self):
        for event in (
            "@nix {",
            {"action": "start", "level": 6, "text": "", "id": 1, "type": 99999},
            {"action": "result", "id": 1, "type": 99999},
            {"action": "result", "id": 1, "type": 104, "fields": []},
        ):
            with self.subTest(event=event):
                self.assertIn(b"ParseNixJSONMessageError", self.replay(event))

    def test_concurrent_downloads_redraw_and_restore_cursor_on_failure(self):
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        termios.tcsetwinsize(slave, (40, 160))

        def read_until(*markers):
            output = bytearray()
            deadline = time.monotonic() + 10
            while not all(marker in output for marker in markers):
                remaining = max(0, deadline - time.monotonic())
                if not select.select([master], [], [], remaining)[0]:
                    self.fail(
                        f"Missing {markers!r} in terminal output {output[-1600:]!r}"
                    )
                output.extend(os.read(master, 65536))
            return output

        def phase(activity, name):
            return {"action": "result", "id": activity, "type": 104, "fields": [name]}

        with subprocess.Popen(
            self.command,
            env={**self.env, "BUILD_STATUS": "42"},
            stdin=subprocess.PIPE,
            stderr=slave,
            stdout=subprocess.PIPE,
        ) as process:
            try:
                for activity, key in enumerate(
                    ("NOM_TEST_ALPHA_DRV", "NOM_TEST_BETA_DRV"), 1
                ):
                    process.stdin.write(
                        encode(
                            {
                                "action": "start",
                                "id": activity,
                                "type": 105,
                                "level": 3,
                                "text": "",
                                "fields": [os.environ[key], "", 0, 0],
                            }
                        )
                    )
                process.stdin.write(
                    encode(phase(1, "download 67.2%"), phase(2, "download 18.3%"))
                )
                process.stdin.flush()
                first = read_until(b"download 67.2%", b"download 18.3%")
                self.assertIn(b"\x1b[?25l", first)
                process.stdin.write(
                    encode(
                        phase(1, "download 2.0%"),
                        phase(2, "downloading (size unknown)"),
                    )
                )
                process.stdin.flush()
                second = read_until(b"download 2.0%", b"downloading (size unknown)")
                self.assertIn(b"\x1b[2K", second)
                process.stdin.write(
                    encode({"action": "msg", "level": 0, "msg": "error: test failure"})
                )
                process.stdin.close()
                read_until(b"error: test failure", b"\x1b[?25h")
                self.assertEqual(process.wait(timeout=10), 42)
            finally:
                if process.poll() is None:
                    process.kill()
