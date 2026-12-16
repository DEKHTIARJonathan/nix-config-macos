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
            "scripts/setup.sh": 'echo "setup $*" >> log\nexit "$CHECK"',
            "default/nix": (
                'test "$(command -v nix)" = "$0" || exit 42\n'
                'echo "default $*" >> log\nexit "$BUILD"'
            ),
            "project/nix": "echo shadow >> log\nexit 1",
            "project/sudo": 'echo "sudo $*" >> log',
        }.items():
            file = self.root / path
            file.parent.mkdir(exist_ok=True)
            file.write_text("#!/bin/sh\n" + body + "\n")
            file.chmod(0o755)

    def run_make(self, *args, check=0, build=0):
        self.log.write_text("")
        result = subprocess.run(
            ["make", *args],
            check=False,
            cwd=self.root,
            env={
                "PATH": str(self.root / "project") + ":" + os.environ["PATH"],
                "CHECK": str(check),
                "BUILD": str(build),
            },
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            result.returncode == 0,
            not (check or build),
            result.stdout + result.stderr,
        )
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
                self.assertEqual(self.run_make(target, check=1), ["setup --check-nix"])

    def test_migration_and_setup_are_separate_from_deployment(self):
        self.assertEqual(self.run_make("migrate-nix"), ["setup --migrate-nix"])
        self.assertEqual(self.run_make("setup"), ["setup "])

    def test_switch_only_after_successful_checked_build(self):
        for profile, args in (
            ("mac", ["install"]),
            ("lightweight", ["install-light"]),
            ("github-runner", ["install", "PROFILE=github-runner"]),
        ):
            with self.subTest(profile=profile):
                guard, build, switch = self.run_make(*args)
                self.assertEqual(guard, "setup --check-nix")
                self.assertTrue(build.startswith("default "))
                self.assertIn(f"build .#darwinConfigurations.{profile}.system", build)
                self.assertIn("--keep-going", build)
                self.assertIn(
                    f"switch --flake .#{profile} --no-update-lock-file", switch
                )
                self.assertEqual(self.run_make(*args, build=1), [guard, build])
