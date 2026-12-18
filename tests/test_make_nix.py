"""Exercise Make dependencies with fake setup, Nix and sudo in a temporary checkout."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


class MakeNixTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / "log"
        source = (Path(__file__).resolve().parents[1] / "Makefile").read_text()
        profile = "/nix/var/nix/profiles/default/bin"
        self.assertIn(profile, source)
        (self.root / "Makefile").write_text(
            source.replace(profile, str(self.root / "default"))
        )
        for path, body in {
            "scripts/setup.sh": (
                'echo "setup $*" >> log\n'
                'if [ "$1" = --check-nix ]; then echo "Trusted: 0" >&2; fi\n'
                'exit "$CHECK"'
            ),
            "default/nix": (
                'test "$(command -v nix)" = "$0" || exit 42\n'
                'echo "default $*" >> log\nexit "$BUILD"'
            ),
            "result/sw/bin/android-quest-tools": 'echo quest >> log\nexit "$QUEST"',
            "project/nix": "echo shadow >> log\nexit 1",
            "project/sudo": 'echo "sudo $*" >> log',
        }.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("#!/bin/sh\n" + body + "\n")
            file.chmod(0o755)

    def run_make(self, *args, check=0, build=0, quest=0):
        self.log.write_text("")
        result = subprocess.run(
            ["make", *args],
            check=False,
            cwd=self.root,
            env={
                "PATH": str(self.root / "project") + ":" + os.environ["PATH"],
                "CHECK": str(check),
                "BUILD": str(build),
                "QUEST": str(quest),
            },
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.returncode == 0,
            not (check or build or quest),
            result.stdout + result.stderr,
        )
        self.stdout = result.stdout
        self.stderr = result.stderr
        self.assertNotIn("scripts/setup.sh", self.stdout)
        self.assertNotIn("PATH=", self.stdout)
        self.assertNotIn("darwin-rebuild switch", self.stdout)
        return self.log.read_text().splitlines()

    def test_failed_check_blocks_every_nix_operation(self):
        for target in (
            "build",
            "build-light",
            "install",
            "install-light",
            "test-nix",
            "lock",
            "clean-cache",
        ):
            with self.subTest(target=target):
                self.assertEqual(
                    self.run_make(target, check=1), ["setup --check-nix-quiet"]
                )
                self.assertNotIn("Determinate Nix ready.", self.stdout)

    def test_explicit_check_requests_full_diagnostics(self):
        self.assertEqual(self.run_make("check-nix"), ["setup --check-nix"])
        self.assertEqual(self.stderr, "Trusted: 0\n")

    def test_migration_and_setup_are_separate_from_deployment(self):
        self.assertEqual(self.run_make("migrate-nix"), ["setup --migrate-nix"])
        self.assertEqual(self.run_make("setup"), ["setup "])

    def test_make_overrides_cannot_bypass_the_checked_client(self):
        expected = self.run_make("build")
        self.assertEqual(
            self.run_make("build", "NIX_BIN=project", "NIX_CLIENT=nix"), expected
        )

    def test_checked_maintenance_commands_use_default_client(self):
        for target, command in (
            ("clean-cache", "store gc"),
            ("lock", "flake update"),
            (
                "test-nix",
                "build --no-update-lock-file --no-link -L .#checks.aarch64-darwin.settings",
            ),
        ):
            with self.subTest(target=target):
                self.assertEqual(
                    self.run_make(target),
                    ["setup --check-nix-quiet", f"default {command}"],
                )
                self.assertEqual(self.stdout, "Determinate Nix ready.\n")

    def test_switch_only_after_successful_checked_build(self):
        for profile, args in (
            ("mac", ["install"]),
            ("lightweight", ["install-light"]),
            ("github-runner", ["install", "PROFILE=github-runner"]),
        ):
            with self.subTest(profile=profile):
                guard, build, *tools, switch = self.run_make(*args)
                self.assertEqual(guard, "setup --check-nix-quiet")
                self.assertEqual(self.stdout.count("Determinate Nix ready."), 1)
                self.assertEqual(
                    build,
                    "default run --no-update-lock-file .#nix-output-monitor -- "
                    f"build .#darwinConfigurations.{profile}.system "
                    "--no-update-lock-file --keep-going --out-link result",
                )
                self.assertEqual(
                    switch,
                    "sudo ./result/sw/bin/darwin-rebuild switch "
                    f"--flake .#{profile} --no-update-lock-file",
                )
                if profile == "github-runner":
                    self.assertEqual(tools, [])
                else:
                    self.assertEqual(tools, ["quest"])
                    self.assertEqual(
                        self.run_make(*args, quest=1), [guard, build, "quest"]
                    )
                if profile == "lightweight":
                    self.assertEqual(self.run_make("build-light"), [guard, build])
                self.assertEqual(self.run_make(*args, build=1), [guard, build])
