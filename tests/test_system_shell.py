"""Exercise system configuration adoption without touching live /etc files."""

import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from prepare_etc import CUSTOM_CONF, prepare


class SystemShellTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.etc = Path(temporary.name)
        self.bashrc = self.etc / "bashrc"

    def test_preserves_bytes_mode_and_existing_backup_and_retries_are_noops(self):
        original = b"# Custom Bash setup\n\xff\n"
        self.bashrc.write_bytes(original)
        self.bashrc.chmod(0o640)
        existing = self.etc / "bashrc.before-nix-darwin"
        existing.write_text("old backup")
        prepare("bashrc", self.etc)
        backups = list(self.etc.glob("bashrc.before-nix-darwin.*/bashrc"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertEqual(stat.S_IMODE(backups[0].stat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE(backups[0].parent.stat().st_mode), 0o700)
        self.assertEqual(existing.read_text(), "old backup")
        prepare("bashrc", self.etc)
        self.bashrc.symlink_to(self.etc / "static/bashrc")
        prepare("bashrc", self.etc)
        self.assertEqual(self.bashrc.readlink(), self.etc / "static/bashrc")
        self.assertEqual(
            list(self.etc.glob("bashrc.before-nix-darwin.*/bashrc")), backups
        )

    def test_refuses_unrelated_symlink_and_directory(self):
        target = self.etc / "custom"
        target.write_text("keep")
        for destination in (target, self.etc / "missing"):
            self.bashrc.symlink_to(destination)
            with self.assertRaises(RuntimeError):
                prepare("bashrc", self.etc)
            self.assertEqual(self.bashrc.readlink(), destination)
            self.bashrc.unlink()
        self.assertEqual(target.read_text(), "keep")
        self.bashrc.mkdir()
        with self.assertRaises(RuntimeError):
            prepare("bashrc", self.etc)
        self.assertEqual(list(self.etc.glob("bashrc.before-nix-darwin*")), [])

    def test_failed_backup_leaves_original_and_can_retry(self):
        self.bashrc.write_text("keep")
        with (
            patch.object(Path, "rename", side_effect=OSError("failed backup")),
            self.assertRaises(OSError),
        ):
            prepare("bashrc", self.etc)
        self.assertEqual(self.bashrc.read_text(), "keep")
        self.assertEqual(list(self.etc.glob("bashrc.before-nix-darwin*")), [])
        prepare("bashrc", self.etc)
        self.assertFalse(self.bashrc.exists())


class DeterminateConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.etc = Path(temporary.name)
        self.conf = self.etc / CUSTOM_CONF
        self.conf.parent.mkdir()
        self.nix_conf = self.conf.with_name("nix.conf")
        self.nix_conf.write_text("!include nix.custom.conf\n")

    def backups(self):
        return list(
            self.conf.parent.glob("nix.custom.conf.before-nix-darwin.*/nix.custom.conf")
        )

    def test_empty_and_comment_only_files_are_preserved_privately_once(self):
        existing = self.conf.with_suffix(".conf.before-nix-darwin")
        existing.write_text("old backup")
        contents = [b"", b"# installer header\r\n  \t\n  # comment without newline"]
        for data in contents:
            self.conf.write_bytes(data)
            self.conf.chmod(0o640)
            prepare(CUSTOM_CONF, self.etc)
            self.assertFalse(self.conf.exists())
            prepare(CUSTOM_CONF, self.etc)
        self.conf.symlink_to(self.etc / "static" / CUSTOM_CONF)
        prepare(CUSTOM_CONF, self.etc)
        self.assertEqual(self.conf.readlink(), self.etc / "static" / CUSTOM_CONF)
        self.assertCountEqual([path.read_bytes() for path in self.backups()], contents)
        for backup in self.backups():
            self.assertEqual(stat.S_IMODE(backup.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o640)
        self.assertEqual(existing.read_text(), "old backup")
        self.assertEqual(self.nix_conf.read_text(), "!include nix.custom.conf\n")

    def test_directives_stay_in_place_without_disclosing_their_contents(self):
        for directive in (
            b"access-tokens = test-secret-value",
            b"include test-secret-value",
            b"!include test-secret-value",
            b"\xff",
        ):
            with self.subTest(directive=directive):
                data = b"# installer\n  " + directive + b"\n"
                self.conf.write_bytes(data)
                with self.assertRaisesRegex(RuntimeError, "README") as error:
                    prepare(CUSTOM_CONF, self.etc)
                self.assertNotIn("test-secret-value", str(error.exception))
                self.assertEqual(self.conf.read_bytes(), data)
        self.assertEqual(self.backups(), [])

    def test_refuses_unrelated_links_and_directories(self):
        target = self.etc / "missing"
        self.conf.symlink_to(target)
        with self.assertRaises(RuntimeError):
            prepare(CUSTOM_CONF, self.etc)
        self.assertEqual(self.conf.readlink(), target)
        self.conf.unlink()
        self.conf.mkdir()
        with self.assertRaises(RuntimeError):
            prepare(CUSTOM_CONF, self.etc)
        self.conf.rmdir()
        self.conf.write_bytes(b"")
        self.conf.parent.rename(target)
        self.conf.parent.symlink_to(target)
        with self.assertRaises(RuntimeError):
            prepare(CUSTOM_CONF, self.etc)
        self.assertTrue(self.conf.exists())
        self.assertEqual(self.backups(), [])

    def test_backup_failure_can_be_retried(self):
        self.conf.write_bytes(b"# keep\n")
        with (
            patch.object(Path, "rename", side_effect=OSError("denied")),
            self.assertRaises(OSError),
        ):
            prepare(CUSTOM_CONF, self.etc)
        self.assertEqual(self.conf.read_bytes(), b"# keep\n")
        self.assertEqual(list(self.conf.parent.glob("*.before-nix-darwin.*")), [])
        prepare(CUSTOM_CONF, self.etc)
        self.assertEqual(len(self.backups()), 1)
