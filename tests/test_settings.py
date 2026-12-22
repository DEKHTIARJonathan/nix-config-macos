"""Exercise migration behavior without touching the real user's preferences."""

import copy
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import restore_settings as restore
import setup_editors as editors
import verify_development_tools as development


@unittest.skipUnless(os.environ.get("QUEST_SETUP"), "Requires the Nix setup command")
class QuestSetupTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory(prefix="Android home ")
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.sdk = self.home / "Library/Android/sdk"
        self.requests = self.home / "requests"

    def setup_sdk(self, reply="y", *, home=None):
        return subprocess.run(
            [os.environ["QUEST_SETUP"]],
            check=False,
            cwd=self.home,
            env=dict(
                os.environ,
                HOME=str(home or self.home),
                REPO_OS_OVERRIDE="linux",
                ANDROID_CLI_BIN="/unexpected/android",
            ),
            input=reply + "\n",
            capture_output=True,
            text=True,
        )

    def test_wrong_home_fails_before_creating_an_sdk(self):
        other = self.home / "other"
        other.mkdir()
        result = self.setup_sdk(home=other)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("configured user", result.stderr)
        self.assertEqual(list(other.iterdir()), [])
        self.assertFalse(self.sdk.exists())

    def test_missing_signing_files_require_build_tools_only(self):
        self.assertEqual(self.setup_sdk().returncode, 0)
        for name in ("lib/apksigner.jar", "zipalign"):
            with self.subTest(name=name):
                self.requests.unlink()
                (self.sdk / "build-tools/36.0.0" / name).unlink()
                result = self.setup_sdk("n")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("setup incomplete", result.stderr)
                self.assertEqual(
                    self.requests.read_text().splitlines()[4:], ["build-tools;36.0.0"]
                )
                self.assertEqual(self.setup_sdk().returncode, 0)

    def test_empty_executables_are_not_usable_tools(self):
        self.assertEqual(self.setup_sdk().returncode, 0)
        for path, package in (
            ("cmdline-tools/latest/bin/sdkmanager", "cmdline-tools;latest"),
            ("build-tools/36.0.0/aapt2", "build-tools;36.0.0"),
            ("build-tools/36.0.0/apksigner", "build-tools;36.0.0"),
            ("build-tools/36.0.0/zipalign", "build-tools;36.0.0"),
        ):
            with self.subTest(path=path):
                self.requests.unlink()
                tool = self.sdk / path
                tool.chmod(0o755)
                tool.write_bytes(b"")
                result = self.setup_sdk()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.requests.read_text().splitlines()[4:], [package])
                self.assertGreater(tool.stat().st_size, 0)

    def test_bootstrap_preserves_existing_tools_and_skips_complete_sdk(self):
        result = self.setup_sdk()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.requests.read_text().splitlines(),
            [
                str(self.sdk),
                str(self.sdk),
                f"--sdk_root={self.sdk}",
                "--install",
                "build-tools;36.0.0",
                "cmdline-tools;latest",
                "platforms;android-36",
            ],
        )
        self.requests.unlink()
        manager = self.sdk / "cmdline-tools/latest/bin/sdkmanager"
        manager.unlink()
        manager.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$HOME/requests"\necho repaired > platforms/android-36/android.jar\n'
        )
        manager.chmod(0o755)
        self.assertEqual(self.setup_sdk().returncode, 0)
        self.assertFalse(self.requests.exists())
        (self.sdk / "platforms/android-36/android.jar").unlink()
        self.assertEqual(self.setup_sdk().returncode, 0)
        self.assertEqual(
            self.requests.read_text().splitlines(),
            [f"--sdk_root={self.sdk}", "--install", "platforms;android-36"],
        )

    def test_declining_license_or_failed_install_blocks_setup_until_retry(self):
        declined = self.setup_sdk("n")
        self.assertNotEqual(declined.returncode, 0)
        self.assertIn("setup incomplete", declined.stderr)
        marker = self.home / "fail"
        marker.touch()
        self.assertEqual(self.setup_sdk().returncode, 17)
        marker.unlink()
        self.assertEqual(self.setup_sdk().returncode, 0)


class AgentSkillsTests(unittest.TestCase):
    def test_copies_every_entry_and_always_replaces_managed_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "settings"
            skills = source / "agent-skills"
            skill = skills / "example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("repository version")
            (skill / ".metadata").write_text("nested hidden file")
            (skill / "run.sh").write_text("#!/bin/sh\n")
            (skill / "run.sh").chmod(0o555)
            (skills / ".hidden").mkdir()
            (skills / ".hidden" / "data").write_text("hidden directory")
            (skills / "README.md").write_text("root file")
            (skills / ".root-file").write_text("hidden root file")
            home = Path(directory) / "home"
            root = home / ".agents/skills"
            unrelated = root / "unrelated"
            unrelated.mkdir(parents=True)
            (unrelated / "SKILL.md").write_text("keep me")

            restore.restore_agent_skills(source, home)
            self.assertEqual((root / "README.md").read_text(), "root file")
            self.assertEqual((root / ".root-file").read_text(), "hidden root file")
            self.assertEqual((root / ".hidden/data").read_text(), "hidden directory")
            self.assertEqual(
                (root / "example/.metadata").read_text(), "nested hidden file"
            )
            self.assertEqual((root / "example/run.sh").stat().st_mode & 0o777, 0o755)

            # Even identical content is replaced and backed up on every run.
            with patch.object(
                restore.shutil, "copytree", wraps=restore.shutil.copytree
            ) as copy:
                restore.restore_agent_skills(source, home)
                self.assertTrue(
                    any(call.args[0] == skill for call in copy.call_args_list)
                )
            backups = list((restore.state_directory(home) / "backups").iterdir())
            self.assertTrue(
                any(path.name.endswith("-agents-example") for path in backups)
            )

            (root / "example/SKILL.md").write_text("local edit")
            (root / "example/obsolete").write_text("remove me")
            restore.restore_agent_skills(source, home)
            self.assertEqual(
                (root / "example/SKILL.md").read_text(), "repository version"
            )
            self.assertFalse((root / "example/obsolete").exists())
            self.assertEqual((unrelated / "SKILL.md").read_text(), "keep me")
            self.assertTrue(
                any(
                    path.is_dir() and (path / "SKILL.md").read_text() == "local edit"
                    for path in (restore.state_directory(home) / "backups").iterdir()
                    if path.name.endswith("-agents-example")
                )
            )

    def test_dry_run_does_not_create_home(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "settings"
            (source / "agent-skills").mkdir(parents=True)
            (source / "agent-skills/file").write_text("data")
            home = Path(directory) / "home"
            restore.restore_agent_skills(source, home, dry_run=True)
            self.assertFalse(home.exists())

    def test_rejects_source_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "settings"
            skills = source / "agent-skills"
            skills.mkdir(parents=True)
            (skills / ".link").symlink_to("missing")
            home = Path(directory) / "home"
            with self.assertRaisesRegex(RuntimeError, "symlink"):
                restore.restore_agent_skills(source, home)
            self.assertFalse(home.exists())


@unittest.skipUnless(
    os.environ.get("DEBLOAT_ACTIVATION_FILE"),
    "Generated activation script is supplied by the Nix check",
)
class DebloatActivationTests(unittest.TestCase):
    def test_every_activation_runs_as_configured_user_and_propagates_failure(self):
        script = Path(os.environ["DEBLOAT_ACTIVATION_FILE"]).read_text()
        # Intercept launchctl entirely: never execute sudo or change services.
        harness = """
id() { printf '501\\n'; }
launchctl() {
  printf '%s\\n' "$@" >> "$DEBLOAT_LOG"
  return "$DEBLOAT_STATUS"
}
"""
        for status in (0, 7):
            with (
                self.subTest(status=status),
                tempfile.TemporaryDirectory() as directory,
            ):
                log = Path(directory) / "commands.log"
                result = subprocess.run(
                    [
                        "/bin/sh",
                        "-c",
                        harness + script + script + '\nprintf "continued\\n"\n',
                    ],
                    env=dict(
                        os.environ, DEBLOAT_LOG=str(log), DEBLOAT_STATUS=str(status)
                    ),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    result.returncode, 0 if status == 0 else 1, result.stderr
                )
                arguments = log.read_text().splitlines()
                count = 2 if status == 0 else 1
                self.assertEqual(arguments.count("balanced"), count)
                width = len(arguments) // count
                for start in range(0, len(arguments), width):
                    command = arguments[start : start + width]
                    self.assertEqual(
                        command[:6],
                        [
                            "asuser",
                            "501",
                            "sudo",
                            "-u",
                            os.environ["DEBLOAT_USERNAME"],
                            "--set-home",
                        ],
                    )
                    self.assertEqual(
                        command[6:8], ["env", "PATH=/usr/bin:/bin:/usr/sbin:/sbin"]
                    )
                    self.assertTrue(command[8].endswith("/bin/python3"))
                    self.assertTrue(command[9].endswith("/bin/debloat"))
                    self.assertEqual(command[10:], ["--preset", "balanced"])
                self.assertEqual("continued" in result.stdout, status == 0)


class FakePreferences:
    def __init__(self, values=None):
        self.values = copy.deepcopy(values or {})
        self.fail = False
        self.writes = 0

    def read(self, domain):
        return copy.deepcopy(self.values.get(domain, {}))

    def write(self, domain, updates):
        if self.fail:
            raise RuntimeError("Simulated preference failure")
        self.values.setdefault(domain, {}).update(copy.deepcopy(updates))
        self.writes += 1


@unittest.skipUnless(
    os.environ.get("PRE_ACTIVATION_FILE"),
    "Generated activation script is supplied by the Nix check",
)
class RosettaActivationTests(unittest.TestCase):
    def test_installation_skip_verification_and_failure_propagation(self):
        script = Path(os.environ["PRE_ACTIVATION_FILE"]).read_text()
        # Replace absolute Apple commands before execution: these tests never
        # install software or depend on the host's actual Rosetta state.
        guard = script.splitlines()[0]
        self.assertIn("/setup.sh --check-nix-quiet || exit 1", guard)
        script = script.replace(guard, 'test "$NIX_READY" = 1 || exit 1')
        script = script.replace("/usr/bin/arch", "mock_arch")
        script = script.replace("/usr/sbin/softwareupdate", "mock_softwareupdate")
        # Stub both privileged file operations before running the script.
        helpers = [line for line in script.splitlines() if "prepare_etc.py" in line]
        self.assertEqual(len(helpers), 2)
        self.assertIn("prepare_etc.py nix/nix.custom.conf || exit 1", helpers[0])
        self.assertIn("prepare_etc.py bashrc || exit 1", helpers[1])
        script = script.replace(helpers[0].split(" ||")[0], 'test "$CONFIG_READY" = 1')
        script = script.replace(helpers[1], "true")
        harness = """
            set -e
            rosetta_ready=$ROSETTA_READY
            mock_arch() {
                printf 'probe %s\\n' "$*" >> "$ROSETTA_LOG"
                test "$rosetta_ready" = 1
            }
            mock_softwareupdate() {
                printf 'install %s\\n' "$*" >> "$ROSETTA_LOG"
                if test "$ROSETTA_INSTALL_FAILS" = 1; then return 42; fi
                rosetta_ready=$ROSETTA_INSTALL_WORKS
            }
        """
        cases = [
            # Nix ready, config safe, Rosetta ready, fails, works, success, probes, installs
            (False, True, False, False, True, False, 0, 0),
            (True, False, False, False, True, False, 0, 0),
            (True, True, True, False, False, True, 2, 0),
            (True, True, False, False, True, True, 3, 1),
            (True, True, False, True, False, False, 1, 1),
            (True, True, False, False, False, False, 2, 1),
        ]
        for nix, safe, ready, fails, works, success, probes, installs in cases:
            with (
                self.subTest(nix=nix, safe=safe, ready=ready, fails=fails, works=works),
                tempfile.TemporaryDirectory() as directory,
            ):
                log = Path(directory) / "commands.log"
                log.touch()
                result = subprocess.run(
                    [
                        "/bin/sh",
                        "-c",
                        harness
                        + script
                        + script
                        + '\nprintf "activation continued\\n"\n',
                    ],
                    check=False,
                    env={
                        "PATH": os.defpath,
                        "NIX_READY": str(int(nix)),
                        "CONFIG_READY": str(int(safe)),
                        "ROSETTA_LOG": str(log),
                        "ROSETTA_READY": str(int(ready)),
                        "ROSETTA_INSTALL_FAILS": str(int(fails)),
                        "ROSETTA_INSTALL_WORKS": str(int(works)),
                    },
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode == 0, success, result.stderr)
                self.assertEqual("activation continued" in result.stdout, success)
                commands = log.read_text().splitlines()
                self.assertEqual(commands.count("probe -x86_64 /usr/bin/true"), probes)
                self.assertEqual(
                    commands.count("install --install-rosetta --agree-to-license"),
                    installs,
                )
                self.assertEqual(len(commands), probes + installs)


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name) / "Home with spaces"
        self.source = ROOT / "settings"
        self.apps = Path(self.temporary.name) / "Applications"
        self.enterContext(patch.object(restore, "APPLICATIONS", self.apps))

    def test_kiri_seeds_missing_values_and_preserves_existing_preferences(self):
        restore.seed_kiri(self.source, self.home, dry_run=True)
        self.assertFalse(self.home.exists())
        target = self.home / ".kiri/ui.json"
        target.parent.mkdir(parents=True)
        original = b'{"theme":"light","extra":true,"termFont":"Menlo","mono":"Other","termFs":18}'
        target.write_bytes(original)
        restore.seed_kiri(self.source, self.home)
        ui = json.loads(target.read_bytes())
        self.assertEqual(ui["theme"], "light")
        self.assertTrue(ui["extra"])
        self.assertEqual(ui["termFont"], "MesloLGS NF")
        self.assertEqual(ui["mono"], "Other")
        self.assertEqual(ui["termFs"], 18)
        self.assertIn("startAtLogin", ui)
        self.assertTrue(target.with_name("vm.json").is_file())
        build = json.loads(target.with_name("build.json").read_bytes())
        self.assertIn("with", build)
        self.assertNotIn("before", build)
        self.assertTrue(target.with_name("builder.json").is_file())
        self.assertFalse(target.with_name("share.json").exists())
        self.assertNotIn("ctxBack", ui)
        self.assertNotIn("lastSeen", ui)
        restore.seed_kiri(self.source, self.home)
        backups = list((restore.state_directory(self.home) / "backups").iterdir())
        self.assertEqual([p.read_bytes() for p in backups], [original])

    def test_finder_preserves_views_backs_up_and_skips_unchanged_preferences(self):
        domain = "com.apple.finder"
        original = {
            "DesktopViewSettings": {
                "IconViewSettings": {
                    "arrangeBy": "none",
                    "iconSize": 48,
                    "gridSpacing": 72,
                    "textSize": 14,
                },
                "OtherSetting": True,
            },
            "StandardViewSettings": {
                "IconViewSettings": {"arrangeBy": "grid", "backgroundType": 1},
                "ListViewSettings": {"sortColumn": "dateModified"},
            },
            "ShowStatusBar": True,
        }
        preferences = FakePreferences({domain: original})
        expected = copy.deepcopy(original)
        for key in ("DesktopViewSettings", "StandardViewSettings"):
            expected[key]["IconViewSettings"]["arrangeBy"] = "name"
        restore.restore_finder(self.source, self.home, preferences)
        self.assertEqual(preferences.values[domain], expected)
        backups = list(restore.state_directory(self.home).glob("backups/*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(plistlib.loads(backups[0].read_bytes()), original)
        self.assertEqual(backups[0].stat().st_mode & 0o777, 0o600)
        restore.restore_finder(self.source, self.home, preferences)
        self.assertEqual(preferences.writes, 1)
        self.assertEqual(
            list(restore.state_directory(self.home).glob("backups/*")), backups
        )

    def test_finder_dry_run_creates_no_preferences_or_state(self):
        preferences = FakePreferences()
        restore.restore_finder(self.source, self.home, preferences, dry_run=True)
        self.assertEqual(preferences.writes, 0)
        self.assertEqual(preferences.values, {})
        self.assertFalse(self.home.exists())

    def test_finder_missing_settings_and_failed_write_remain_retryable(self):
        preferences = FakePreferences()
        preferences.fail = True
        with self.assertRaisesRegex(RuntimeError, "Simulated"):
            restore.restore_finder(self.source, self.home, preferences)
        self.assertEqual(preferences.values, {})
        self.assertFalse(
            (restore.state_directory(self.home) / "finder-restored").exists()
        )
        preferences.fail = False
        restore.restore_finder(self.source, self.home, preferences)
        self.assertEqual(
            preferences.values["com.apple.finder"],
            {
                key: {"IconViewSettings": {"arrangeBy": "name"}}
                for key in ("DesktopViewSettings", "StandardViewSettings")
            },
        )

    def test_finder_refuses_malformed_views_without_writing(self):
        for value in ([], {"IconViewSettings": "invalid"}):
            with self.subTest(value=value):
                preferences = FakePreferences(
                    {"com.apple.finder": {"StandardViewSettings": value}}
                )
                with self.assertRaisesRegex(TypeError, "Expected a dictionary"):
                    restore.restore_finder(self.source, self.home, preferences)
                self.assertEqual(preferences.writes, 0)
                self.assertFalse(self.home.exists())

    def test_all_once_maintains_finder_and_reports_write_failure(self):
        preferences = FakePreferences()
        arguments = ["mac-config-restore", "all", "--once", "--home", str(self.home)]
        with (
            patch.object(sys, "argv", arguments),
            patch.dict(os.environ, {"DRY_RUN": ""}),
            patch.object(restore.os, "geteuid", return_value=501),
            patch.object(restore, "seed_editors"),
            patch.object(restore, "restore_editor_fonts"),
            patch.object(restore, "restore_gitkraken_fonts"),
            patch.object(restore, "restore_editor_keybindings"),
            patch.object(restore, "restore_desktop"),
            patch.object(restore, "Preferences", return_value=preferences),
        ):
            self.assertEqual(restore.main(), 0)
            preferences.values["com.apple.finder"]["DesktopViewSettings"][
                "IconViewSettings"
            ]["arrangeBy"] = "none"
            preferences.fail = True
            self.assertEqual(restore.main(), 1)
            preferences.fail = False
            self.assertEqual(restore.main(), 0)
        self.assertEqual(preferences.writes, 2)

    def test_zshrc_migrates_managed_link_without_changing_store_file(self):
        store = Path(self.temporary.name) / "store"
        generated = store / "example-home-manager-files/.zshrc"
        generated.parent.mkdir(parents=True)
        generated.write_bytes(b"# generated configuration\n")
        generated.chmod(0o444)
        self.home.mkdir()
        target = self.home / ".zshrc"
        target.symlink_to(generated)
        restore.seed_zshrc(self.home, store=store)
        self.assertFalse(target.is_symlink())
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertIn(b'source "$HOME/.config/zsh/nix-zshrc"', target.read_bytes())
        self.assertNotIn(b"# generated configuration", target.read_bytes())
        self.assertEqual(generated.read_bytes(), b"# generated configuration\n")
        backups = list((restore.state_directory(self.home) / "backups").iterdir())
        self.assertEqual([p.read_bytes() for p in backups], [generated.read_bytes()])
        self.assertFalse(backups[0].is_symlink())
        with target.open("ab") as stream:
            stream.write(b"# Docker additions\n")
        previous = target.read_bytes()
        restore.seed_zshrc(self.home, store=store)
        self.assertEqual(target.read_bytes(), previous)
        self.assertEqual(list(backups[0].parent.iterdir()), backups)

    def test_zshrc_adopts_existing_file_and_preserves_content(self):
        self.home.mkdir()
        target = self.home / ".zshrc"
        original = b"# existing user settings\nexport PERSONAL=value\n"
        target.write_bytes(original)
        restore.seed_zshrc(self.home)
        self.assertTrue(target.read_bytes().endswith(original))
        backups = list((restore.state_directory(self.home) / "backups").iterdir())
        self.assertEqual([p.read_bytes() for p in backups], [original])

    def test_zshrc_preserves_unmanaged_and_dangling_symlinks(self):
        self.home.mkdir()
        external = self.home / "external"
        external.write_bytes(b"unchanged")
        for destination in (external, self.home / "absent"):
            with self.subTest(destination=destination):
                target = self.home / ".zshrc"
                target.symlink_to(destination)
                with self.assertRaisesRegex(RuntimeError, "unmanaged symlink"):
                    restore.seed_zshrc(self.home)
                self.assertEqual(target.readlink(), destination)
                self.assertEqual(external.read_bytes(), b"unchanged")
                self.assertFalse(restore.state_directory(self.home).exists())
                target.unlink()

    def test_zshrc_dry_run_and_failed_write_are_retryable(self):
        restore.seed_zshrc(self.home, dry_run=True)
        self.assertFalse(self.home.exists())
        self.home.mkdir()
        target = self.home / ".zshrc"
        target.write_bytes(b"# existing settings\n")
        with (
            patch.object(
                restore.os, "replace", side_effect=OSError("simulated write failure")
            ),
            self.assertRaises(OSError),
        ):
            restore.seed_zshrc(self.home)
        self.assertEqual(target.read_bytes(), b"# existing settings\n")
        restore.seed_zshrc(self.home)
        self.assertTrue(target.read_bytes().endswith(b"# existing settings\n"))

    def test_editor_seed_preserves_edits_and_broken_symlink(self):
        zed = self.home / ".config/zed/settings.json"
        zed.parent.mkdir(parents=True)
        zed.symlink_to(self.home / "absent")
        restore.seed_editors(self.source, self.home)
        code = self.home / "Library/Application Support/Code/User/settings.json"
        self.assertNotIn("dart.flutterSdkPath", json.loads(code.read_text()))
        code.write_text('{"userEdit": true}')
        restore.seed_editors(self.source, self.home)
        self.assertTrue(json.loads(code.read_text())["userEdit"])
        self.assertTrue(zed.is_symlink())

    def test_explicit_editor_restore_backs_up_without_following_symlinks(self):
        restore.seed_editors(self.source, self.home)
        zed = self.home / ".config/zed/settings.json"
        external = self.home / "external.json"
        external.write_text("external data")
        zed.unlink()
        zed.symlink_to(external)
        restore.seed_editors(self.source, self.home, replace=True)
        self.assertFalse(zed.is_symlink())
        self.assertEqual(external.read_text(), "external data")
        backups = list((restore.state_directory(self.home) / "backups").iterdir())
        self.assertTrue(
            any(p.is_symlink() and p.readlink() == external for p in backups)
        )

    def test_dry_run_has_no_files_or_preference_writes(self):
        preferences = FakePreferences()
        restore.seed_editors(self.source, self.home, dry_run=True)
        restore.restore_desktop(
            "terminal", self.source, self.home, preferences, once=True, dry_run=True
        )
        self.assertFalse(self.home.exists())
        self.assertEqual(preferences.writes, 0)

    def test_editor_fonts_preserve_settings_backup_and_repeat_without_writes(self):
        restore.seed_editors(self.source, self.home)
        code = self.home / "Library/Application Support/Code/User/settings.json"
        zed = self.home / ".config/zed/settings.json"
        original_code = b"""{// personal settings
          "terminal.integrated.fontFamily": "Menlo",
          "terminal.integrated.fontSize": 17,
          "editor.fontFamily": "Other font",
          "workbench.settings.applyToAllProfiles": ["editor.fontSize"],
        }"""
        original_zed = b'{"terminal": {"font_size": 19, "font_family": "Menlo"}, "ui_font_size": 16}'
        code.write_bytes(original_code)
        zed.write_bytes(original_zed)
        restore.restore_editor_fonts(self.source, self.home, dry_run=True)
        self.assertEqual(code.read_bytes(), original_code)
        self.assertFalse(restore.state_directory(self.home).exists())
        restore.restore_editor_fonts(self.source, self.home)
        updated_code = json.loads(code.read_text())
        self.assertEqual(
            updated_code["terminal.integrated.fontFamily"], "'MesloLGS NF'"
        )
        self.assertEqual(updated_code["terminal.integrated.fontSize"], 17)
        self.assertEqual(updated_code["editor.fontFamily"], "Other font")
        self.assertEqual(
            updated_code["workbench.settings.applyToAllProfiles"],
            ["editor.fontSize", "terminal.integrated.fontFamily"],
        )
        updated_zed = json.loads(zed.read_text())
        self.assertEqual(
            updated_zed,
            {
                "terminal": {"font_size": 19, "font_family": "MesloLGS NF"},
                "ui_font_size": 16,
            },
        )
        folder = restore.state_directory(self.home) / "backups"
        backups = list(folder.iterdir())
        self.assertCountEqual(
            [p.read_bytes() for p in backups], [original_code, original_zed]
        )
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in backups))
        with patch.object(restore, "atomic_write") as write:
            restore.restore_editor_fonts(self.source, self.home)
            write.assert_not_called()
        self.assertCountEqual(list(folder.iterdir()), backups)

    def test_editor_fonts_skip_missing_files_and_refuse_symlinks(self):
        restore.restore_editor_fonts(self.source, self.home)
        self.assertFalse(self.home.exists())
        code = self.home / "Library/Application Support/Code/User/settings.json"
        code.parent.mkdir(parents=True)
        external = self.home / "external.json"
        external.write_text("{}")
        for destination in (external, self.home / "absent"):
            code.symlink_to(destination)
            with self.assertRaisesRegex(RuntimeError, "symlink"):
                restore.restore_editor_fonts(self.source, self.home)
            self.assertEqual(code.readlink(), destination)
            self.assertEqual(external.read_text(), "{}")
            code.unlink()
        code.parent.rename(code.parent.with_name("RealUser"))
        code.parent.symlink_to(
            code.parent.with_name("RealUser"), target_is_directory=True
        )
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            restore.restore_editor_fonts(self.source, self.home)
        self.assertFalse(restore.state_directory(self.home).exists())

    def test_editor_fonts_invalid_settings_are_preserved(self):
        code = self.home / "Library/Application Support/Code/User/settings.json"
        code.parent.mkdir(parents=True)
        for content in (
            "broken",
            "[]",
            '{"workbench.settings.applyToAllProfiles": null}',
            '{"duplicate": 1, "duplicate": 2}',
        ):
            code.write_text(content)
            with self.assertRaises(ValueError):
                restore.restore_editor_fonts(self.source, self.home)
            self.assertEqual(code.read_text(), content)
            self.assertFalse(restore.state_directory(self.home).exists())

    def test_editor_font_failed_write_preserves_original_and_can_retry(self):
        code = self.home / "Library/Application Support/Code/User/settings.json"
        code.parent.mkdir(parents=True)
        code.write_bytes(b"{}")
        replace = restore.os.replace

        def fail_settings_write(source, target):
            if target == code:
                raise OSError("simulated write failure")
            return replace(source, target)

        with (
            patch.object(restore.os, "replace", side_effect=fail_settings_write),
            self.assertRaises(OSError),
        ):
            restore.restore_editor_fonts(self.source, self.home)
        self.assertEqual(code.read_bytes(), b"{}")
        backups = list((restore.state_directory(self.home) / "backups").iterdir())
        self.assertEqual([p.read_bytes() for p in backups], [b"{}"])
        restore.restore_editor_fonts(self.source, self.home)
        self.assertEqual(
            json.loads(code.read_text())["terminal.integrated.fontFamily"],
            "'MesloLGS NF'",
        )

    def test_vscodium_seeds_only_terminal_keys_and_maintains_existing_settings(self):
        (self.apps / "VSCodium.app").mkdir(parents=True)
        target = self.home / "Library/Application Support/VSCodium/User/settings.json"
        restore.restore_editor_fonts(self.source, self.home, dry_run=True)
        self.assertFalse(self.home.exists())
        restore.restore_editor_fonts(self.source, self.home)
        key = "terminal.integrated.fontFamily"
        shared = "workbench.settings.applyToAllProfiles"
        self.assertEqual(
            json.loads(target.read_bytes()), {key: "'MesloLGS NF'", shared: [key]}
        )
        original = b'{"editor.fontFamily":"Other","terminal.integrated.fontSize":18}'
        target.write_bytes(original)
        restore.restore_editor_fonts(self.source, self.home)
        restore.restore_editor_fonts(self.source, self.home)
        self.assertEqual(
            json.loads(target.read_bytes()),
            json.loads(original) | {key: "'MesloLGS NF'", shared: [key]},
        )
        (backup,) = (restore.state_directory(self.home) / "backups").iterdir()
        self.assertEqual(backup.read_bytes(), original)
        target.unlink()
        target.symlink_to(self.home / "outside")
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            restore.restore_editor_fonts(self.source, self.home)

    def test_editor_font_errors_do_not_block_other_editors(self):
        code = self.home / "Library/Application Support/Code/User/settings.json"
        codium = self.home / "Library/Application Support/VSCodium/User/settings.json"
        zed = self.home / ".config/zed/settings.json"
        for target in (code, codium, zed):
            target.parent.mkdir(parents=True)
        code.write_bytes(b"{}")
        codium.symlink_to(self.home / "outside")
        zed.write_bytes(b"{}")
        arguments = ["restore_settings", "editor-fonts", "--home", str(self.home)]
        with (
            patch.object(sys, "argv", arguments),
            patch.object(restore.os, "geteuid", return_value=501),
            patch.dict(os.environ, {"DRY_RUN": ""}),
        ):
            self.assertEqual(restore.main(), 1)
        self.assertTrue(codium.is_symlink())
        self.assertEqual(
            json.loads(code.read_bytes())["terminal.integrated.fontFamily"],
            "'MesloLGS NF'",
        )
        self.assertEqual(
            json.loads(zed.read_bytes())["terminal"]["font_family"], "MesloLGS NF"
        )
        code.write_bytes(b"broken")
        zed.write_bytes(b"{}")
        with self.assertRaises(RuntimeError) as errors:
            restore.restore_editor_fonts(self.source, self.home)
        self.assertIn("code:", str(errors.exception))
        self.assertIn("vscodium:", str(errors.exception))
        self.assertEqual(code.read_bytes(), b"broken")
        self.assertEqual(
            json.loads(zed.read_bytes())["terminal"]["font_family"], "MesloLGS NF"
        )

    def test_android_waits_for_first_launch_and_pending_import(self):
        info = self.apps / "Android Studio.app/Contents/Resources/product-info.json"
        info.parent.mkdir(parents=True)
        info.write_text('{"dataDirectoryName":"AndroidStudio2026.2.1"}')
        config = self.home / "Library/Application Support/Google/AndroidStudio2026.2.1"
        restore.restore_android_studio_fonts(self.source, self.home)
        self.assertFalse(self.home.exists())
        config.mkdir(parents=True)
        restore.restore_android_studio_fonts(self.source, self.home)
        self.assertFalse((config / "options").exists())
        (config / "options").mkdir()
        marker = config / "migrate.config"
        marker.touch()
        restore.restore_android_studio_fonts(self.source, self.home)
        target = config / "options/terminal-font.xml"
        self.assertFalse(target.exists())
        self.assertTrue(marker.exists())
        marker.unlink()
        restore.restore_android_studio_fonts(self.source, self.home)
        self.assertTrue(target.is_file())

    def test_android_terminal_preserves_size_and_other_components(self):
        info = self.apps / "Android Studio.app/Contents/Resources/product-info.json"
        info.parent.mkdir(parents=True)
        info.write_text('{"dataDirectoryName":"AndroidStudio2026.2.1"}')
        target = (
            self.home
            / "Library/Application Support/Google/AndroidStudio2026.2.1/options/terminal-font.xml"
        )
        target.parent.mkdir(parents=True)
        restore.restore_android_studio_fonts(self.source, self.home, dry_run=True)
        self.assertFalse(target.exists())
        restore.restore_android_studio_fonts(self.source, self.home)
        self.assertIn(b'FONT_FAMILY" value="MesloLGS NF"', target.read_bytes())
        original = b'<application><component name="TerminalFontOptions"><option name="FONT_SIZE" value="18"/><option name="FONT_FAMILY" value="Menlo"/></component><component name="Other"/></application>'
        target.write_bytes(original)
        restore.restore_android_studio_fonts(self.source, self.home)
        restore.restore_android_studio_fonts(self.source, self.home)
        self.assertIn(b'FONT_SIZE" value="18"', target.read_bytes())
        self.assertIn(b'name="Other"', target.read_bytes())
        self.assertNotIn(b"Menlo", target.read_bytes())
        (backup,) = (restore.state_directory(self.home) / "backups").iterdir()
        self.assertEqual(backup.read_bytes(), original)
        target.write_bytes(b"broken")
        with self.assertRaises(ValueError):
            restore.restore_android_studio_fonts(self.source, self.home)
        self.assertEqual(target.read_bytes(), b"broken")

    def test_xcode_repairs_only_console_fonts_and_retries_failed_selection(self):
        domain = "com.apple.dt.Xcode"
        light = "XCFontAndColorCurrentTheme"
        dark = "XCFontAndColorCurrentDarkTheme"
        folder = self.home / "Library/Developer/Xcode/UserData/FontAndColorThemes"
        builtins = (
            self.apps
            / "Xcode.app/Contents/SharedFrameworks/DVTUserInterfaceKit.framework/Resources/FontAndColorThemes"
        )
        builtins.mkdir(parents=True)
        theme = {
            "DVTConsoleDebuggerPromptTextFont": "Menlo - 16.5",
            "DVTConsoleExectuableOutputTextFont": "Menlo - 14",
            "DVTSourceTextSyntaxFonts": {"text": "Other - 17"},
            "DVTConsoleTextBackgroundColor": "1 1 1 1",
        }
        original = plistlib.dumps(theme)
        default = builtins / "Default (Light).xccolortheme"
        default.write_bytes(original)
        folder.mkdir(parents=True)
        custom = folder / "Personal.xccolortheme"
        custom.write_bytes(original)
        preferences = FakePreferences({domain: {dark: custom.name, "other": True}})
        restore.restore_xcode_fonts(self.home, preferences, dry_run=True)
        self.assertEqual(list(folder.iterdir()), [custom])
        self.assertEqual(custom.read_bytes(), original)
        self.assertEqual(preferences.writes, 0)
        preferences.fail = True
        with self.assertRaises(RuntimeError):
            restore.restore_xcode_fonts(self.home, preferences)
        preferences.fail = False
        restore.restore_xcode_fonts(self.home, preferences)
        selected = preferences.read(domain)
        self.assertEqual(selected[dark], custom.name)
        self.assertTrue(selected["other"])
        self.assertEqual(default.read_bytes(), original)
        for key in [light, dark]:
            self.assertEqual(
                plistlib.loads((folder / selected[key]).read_bytes()),
                theme
                | {
                    "DVTConsoleDebuggerPromptTextFont": "MesloLGS-NF-Regular - 16.5",
                    "DVTConsoleExectuableOutputTextFont": "MesloLGS-NF-Regular - 14",
                },
            )
        with patch.object(restore, "atomic_write") as write:
            restore.restore_xcode_fonts(self.home, preferences)
            write.assert_not_called()
        self.assertEqual(preferences.writes, 1)
        custom.unlink()
        custom.symlink_to(default)
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            restore.restore_xcode_fonts(self.home, preferences)

    def test_xcode_preserves_customized_copies_and_reuses_numbered_theme(self):
        domain = "com.apple.dt.Xcode"
        key = "XCFontAndColorCurrentTheme"
        builtins = (
            self.apps
            / "Xcode.app/Contents/SharedFrameworks/DVTUserInterfaceKit.framework/Resources/FontAndColorThemes"
        )
        builtins.mkdir(parents=True)
        default = builtins / "Default (Light).xccolortheme"
        field = "DVTConsoleDebuggerOutputTextFont"
        default.write_bytes(plistlib.dumps({field: "Menlo - 12.0"}))
        folder = self.home / "Library/Developer/Xcode/UserData/FontAndColorThemes"
        prefs = FakePreferences({domain: {key: default.name}})
        restore.restore_xcode_fonts(self.home, prefs)
        first = folder / prefs.read(domain)[key]
        customized = plistlib.dumps(
            {field: "MesloLGS-NF-Regular - 12.0", "DVTLineSpacing": 1.5}
        )
        first.write_bytes(customized)
        prefs.values[domain][key] = default.name
        restore.restore_xcode_fonts(self.home, prefs, dry_run=True)
        self.assertEqual(list(folder.iterdir()), [first])
        self.assertEqual(prefs.read(domain)[key], default.name)
        prefs.fail = True
        with self.assertRaisesRegex(RuntimeError, "Simulated preference failure"):
            restore.restore_xcode_fonts(self.home, prefs)
        prefs.fail = False
        restore.restore_xcode_fonts(self.home, prefs)
        second = folder / prefs.read(domain)[key]
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_bytes(), customized)
        self.assertEqual(
            plistlib.loads(second.read_bytes()), {field: "MesloLGS-NF-Regular - 12.0"}
        )
        self.assertCountEqual(folder.iterdir(), [first, second])

    def test_gitkraken_fonts_preserve_profiles_and_backup_only_on_change(self):
        targets = [
            self.home / f".gitkraken/profiles/{name}/profile" for name in ("one", "two")
        ]
        original = b'{"cli":{"fontFamily":"Menlo","fontSize":17},"editor":{"fontFamily":"Menlo"},"other":true}'
        for target in targets:
            target.parent.mkdir(parents=True)
            target.write_bytes(original)
        restore.restore_gitkraken_fonts(self.source, self.home, dry_run=True)
        self.assertFalse(restore.state_directory(self.home).exists())
        self.assertTrue(all(target.read_bytes() == original for target in targets))
        restore.restore_gitkraken_fonts(self.source, self.home)
        for target in targets:
            self.assertEqual(
                json.loads(target.read_bytes()),
                {
                    "cli": {"fontFamily": '"MesloLGS NF"', "fontSize": 17},
                    "editor": {"fontFamily": "Menlo"},
                    "other": True,
                },
            )
        backups = list((restore.state_directory(self.home) / "backups").iterdir())
        self.assertEqual([p.read_bytes() for p in backups], [original, original])
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in backups))
        with (
            patch.object(restore, "atomic_write") as write,
            patch.object(restore.subprocess, "run") as run,
        ):
            restore.restore_gitkraken_fonts(self.source, self.home)
            write.assert_not_called()
            run.assert_not_called()

    def test_gitkraken_fonts_failed_write_is_retryable(self):
        target = self.home / ".gitkraken/profiles/one/profile"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"{}")
        replace = restore.os.replace

        def fail_profile_write(source, destination):
            if destination == target:
                raise OSError("simulated write failure")
            return replace(source, destination)

        with (
            patch.object(restore.os, "replace", side_effect=fail_profile_write),
            self.assertRaises(OSError),
        ):
            restore.restore_gitkraken_fonts(self.source, self.home)
        self.assertEqual(target.read_bytes(), b"{}")
        restore.restore_gitkraken_fonts(self.source, self.home)
        self.assertEqual(
            json.loads(target.read_bytes())["cli"]["fontFamily"], '"MesloLGS NF"'
        )

    def test_gitkraken_fonts_migrate_unquoted_value_rejected_by_app(self):
        target = self.home / ".gitkraken/profiles/one/profile"
        target.parent.mkdir(parents=True)
        original = b'{"cli":{"fontFamily":"MesloLGS NF","fontSize":14},"editor":{"fontFamily":"Menlo"}}'
        target.write_bytes(original)
        restore.restore_gitkraken_fonts(self.source, self.home)
        settings = json.loads(target.read_bytes())
        # Literal option value emitted by GitKraken 12.6's font selector. Its
        # startup validation resets any unmatched value to the default font.
        self.assertEqual(settings["cli"]["fontFamily"], '"MesloLGS NF"')
        self.assertEqual(settings["cli"]["fontSize"], 14)
        self.assertEqual(settings["editor"]["fontFamily"], "Menlo")
        backups = list((restore.state_directory(self.home) / "backups").iterdir())
        self.assertEqual([p.read_bytes() for p in backups], [original])
        with patch.object(restore, "atomic_write") as write:
            restore.restore_gitkraken_fonts(self.source, self.home)
            write.assert_not_called()

    def test_gitkraken_fonts_preserve_invalid_files_and_refuse_symlinks(self):
        restore.restore_gitkraken_fonts(self.source, self.home)
        self.assertFalse(self.home.exists())
        target = self.home / ".gitkraken/profiles/one/profile"
        target.parent.mkdir(parents=True)
        for content in ("broken", "[]", '{"cli":null}', '{"cli":{},"cli":{}}'):
            target.write_text(content)
            with self.assertRaises(ValueError):
                restore.restore_gitkraken_fonts(self.source, self.home)
            self.assertEqual(target.read_text(), content)
        target.unlink()
        target.symlink_to(self.home / "absent")
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            restore.restore_gitkraken_fonts(self.source, self.home)
        target.unlink()
        target.parent.rename(target.parent.with_name("real"))
        target.parent.symlink_to(
            target.parent.with_name("real"), target_is_directory=True
        )
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            restore.restore_gitkraken_fonts(self.source, self.home)
        self.assertFalse(restore.state_directory(self.home).exists())

    def test_editor_keybindings_preserve_other_actions_and_are_idempotent(self):
        restore.seed_editors(self.source, self.home)
        code = self.home / "Library/Application Support/Code/User/keybindings.json"
        profile = code.parent / "profiles/custom/keybindings.json"
        profile.parent.mkdir(parents=True)
        empty_profile = code.parent / "profiles/new/keybindings.json"
        empty_profile.parent.mkdir(parents=True)
        codium = (
            self.home / "Library/Application Support/VSCodium/User/keybindings.json"
        )
        codium_profile = codium.parent / "profiles/custom/keybindings.json"
        codium_profile.parent.mkdir(parents=True)
        zed = self.home / ".config/zed/keymap.json"
        code_original = (
            b'[{"key":"shift+enter","command":"userAction","when":"editorTextFocus"}]'
        )
        zed_original = b'[{"context":"Editor","bindings":{"shift-enter":"userAction"}}]'
        for target, content in (
            (code, code_original),
            (profile, code_original),
            (codium_profile, code_original),
            (zed, zed_original),
        ):
            target.write_bytes(content)
        restore.restore_editor_keybindings(self.source, self.home, dry_run=True)
        self.assertEqual(code.read_bytes(), code_original)
        self.assertFalse(codium.exists())
        self.assertFalse(restore.state_directory(self.home).exists())
        restore.restore_editor_keybindings(self.source, self.home)
        self.assertEqual(
            json.loads(empty_profile.read_bytes())[-1]["when"], "terminalFocus"
        )
        for target in (code, profile, codium_profile):
            updated = json.loads(target.read_bytes())
            self.assertEqual(updated[:-1], json.loads(code_original))
            self.assertEqual(updated[-1:], json.loads(codium.read_bytes()))
        self.assertEqual(
            json.loads(codium.read_bytes()),
            [
                {
                    "key": "shift+enter",
                    "command": "workbench.action.terminal.sendSequence",
                    "when": "terminalFocus",
                    "args": {"text": "\x1b[13;2u"},
                }
            ],
        )
        updated = json.loads(zed.read_bytes())
        self.assertEqual(updated[:-1], json.loads(zed_original))
        self.assertEqual(
            updated[-1],
            {
                "context": "Terminal",
                "bindings": {"shift-enter": ["terminal::SendText", "\x1b[13;2u"]},
            },
        )
        with patch.object(restore, "atomic_write") as write:
            restore.restore_editor_keybindings(self.source, self.home)
            write.assert_not_called()
        backups = list((restore.state_directory(self.home) / "backups").iterdir())
        self.assertCountEqual(
            [p.read_bytes() for p in backups],
            [code_original, code_original, code_original, zed_original],
        )

    def test_installed_vscodium_gets_keybinding_before_first_launch(self):
        (self.apps / "VSCodium.app").mkdir(parents=True)
        target = (
            self.home / "Library/Application Support/VSCodium/User/keybindings.json"
        )
        restore.restore_editor_keybindings(self.source, self.home, dry_run=True)
        self.assertFalse(self.home.exists())
        restore.restore_editor_keybindings(self.source, self.home)
        self.assertEqual(
            json.loads(target.read_bytes())[0]["args"]["text"], "\x1b[13;2u"
        )
        self.assertFalse(target.with_name("settings.json").exists())

    def test_keybinding_failures_do_not_block_other_profiles_or_editors(self):
        code = self.home / "Library/Application Support/Code/User/keybindings.json"
        codium = (
            self.home / "Library/Application Support/VSCodium/User/keybindings.json"
        )
        broken = codium.parent / "profiles/broken/keybindings.json"
        other = codium.parent / "profiles/other/keybindings.json"
        zed = self.home / ".config/zed/keymap.json"
        for target in (code, broken, other, zed):
            target.parent.mkdir(parents=True)
        code.write_bytes(b"broken")
        broken.symlink_to(self.home / "outside")
        with self.assertRaises(RuntimeError) as errors:
            restore.restore_editor_keybindings(self.source, self.home)
        self.assertIn("code:", str(errors.exception))
        self.assertIn("vscodium:", str(errors.exception))
        self.assertEqual(code.read_bytes(), b"broken")
        self.assertTrue(broken.is_symlink())
        self.assertFalse((self.home / "outside").exists())
        for target in (codium, other):
            self.assertEqual(
                json.loads(target.read_bytes())[0]["when"], "terminalFocus"
            )
        self.assertEqual(json.loads(zed.read_bytes())[0]["context"], "Terminal")

    def test_editor_keybindings_missing_invalid_and_symlink_files(self):
        restore.restore_editor_keybindings(self.source, self.home)
        self.assertFalse(self.home.exists())
        target = self.home / "Library/Application Support/Code/User/keybindings.json"
        target.parent.mkdir(parents=True)
        for content in ("broken", "{}", "[null]", '[{"key":1,"key":2}]'):
            target.write_text(content)
            with self.assertRaises(ValueError):
                restore.restore_editor_keybindings(self.source, self.home)
            self.assertEqual(target.read_text(), content)
        target.unlink()
        target.symlink_to(self.home / "absent")
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            restore.restore_editor_keybindings(self.source, self.home)
        self.assertFalse(restore.state_directory(self.home).exists())
        target.unlink()
        restore.restore_editor_keybindings(self.source, self.home, dry_run=True)
        self.assertFalse(target.exists())
        restore.restore_editor_keybindings(self.source, self.home)
        self.assertEqual(
            json.loads(target.read_bytes())[-1]["args"]["text"], "\x1b[13;2u"
        )

    def test_editor_keybindings_failed_write_preserves_original_for_retry(self):
        target = self.home / ".config/zed/keymap.json"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"[]")
        replace = restore.os.replace

        def fail_keymap_write(source, destination):
            if destination == target:
                raise OSError("simulated write failure")
            return replace(source, destination)

        with (
            patch.object(restore.os, "replace", side_effect=fail_keymap_write),
            self.assertRaises(OSError),
        ):
            restore.restore_editor_keybindings(self.source, self.home)
        self.assertEqual(target.read_bytes(), b"[]")
        restore.restore_editor_keybindings(self.source, self.home)
        self.assertEqual(json.loads(target.read_bytes())[-1]["context"], "Terminal")

    def test_all_once_repairs_gitkraken_without_querying_or_stopping_processes(self):
        target = self.home / ".gitkraken/profiles/one/profile"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"{}")
        arguments = [
            "restore_settings",
            "all",
            "--once",
            "--home",
            str(self.home),
            "--source",
            str(self.source),
        ]
        with (
            patch.object(sys, "argv", arguments),
            patch.object(restore.os, "geteuid", return_value=501),
            patch.object(
                restore.subprocess,
                "run",
                side_effect=AssertionError("Must not query or stop GitKraken"),
            ),
            patch.object(restore, "Preferences", return_value=FakePreferences()),
            patch.object(restore, "restore_desktop"),
        ):
            self.assertEqual(restore.main(), 0)
        self.assertEqual(
            json.loads(target.read_bytes())["cli"]["fontFamily"], '"MesloLGS NF"'
        )
        keymap = self.home / ".config/zed/keymap.json"
        self.assertEqual(json.loads(keymap.read_bytes())[-1]["context"], "Terminal")

    def test_terminal_merges_binary_data_and_only_restores_once(self):
        domain = "com.apple.Terminal"
        preferences = FakePreferences(
            {domain: {"Window Settings": {"Personal": {"value": 1}}, "unrelated": 7}}
        )
        restore.restore_desktop(
            "terminal", self.source, self.home, preferences, once=True
        )
        current = preferences.read(domain)
        self.assertIn("Personal", current["Window Settings"])
        self.assertEqual(current["unrelated"], 7)
        profile = current["Window Settings"]["Basic"]
        self.assertIsInstance(profile["Font"], bytes)
        self.assertEqual(current["Default Window Settings"], "Basic")
        self.assertEqual(current["Startup Window Settings"], "Basic")
        for name in ["Basic", "Basic (Shift-Enter)", "Clear Dark", "Personal"]:
            keys = current["Window Settings"][name]["keyMapBoundKeys"]
            self.assertEqual(keys["$000D"], "\x1b[13;2u")
            self.assertEqual(keys["$0003"], "\x1b[13;2u")
            self.assertNotIn("@F702", keys)
            self.assertNotIn("@F703", keys)
        preferences.values[domain]["Default Window Settings"] = "Personal"
        restore.restore_desktop(
            "terminal", self.source, self.home, preferences, once=True
        )
        self.assertEqual(preferences.writes, 1)
        self.assertEqual(
            preferences.read(domain)["Default Window Settings"], "Personal"
        )
        restore.restore_desktop("terminal", self.source, self.home, preferences)
        self.assertEqual(preferences.writes, 2)

    def test_terminal_keybindings_migrate_existing_profiles_without_resetting_them(
        self,
    ):
        domain = "com.apple.Terminal"
        original = {
            "Default Window Settings": "Personal",
            "Window Settings": {
                "Personal": {
                    "Font": b"custom font",
                    "keyMapBoundKeys": {
                        "F704": "custom",
                        "@F702": "\x01",
                        "@F703": "\x05",
                    },
                },
                "Clear Dark": {
                    "Font": b"modified font",
                    "keyMapBoundKeys": {"$000D": "\r", "@F703": "custom"},
                },
            },
            "unrelated": True,
        }
        preferences = FakePreferences({domain: original})
        marker = restore.state_directory(self.home) / "terminal-restored"
        marker.parent.mkdir(parents=True)
        marker.touch()
        restore.restore_desktop(
            "terminal", self.source, self.home, preferences, once=True, dry_run=True
        )
        self.assertEqual(preferences.writes, 0)
        self.assertFalse((marker.parent / "backups").exists())

        restore.restore_desktop(
            "terminal", self.source, self.home, preferences, once=True
        )
        current = preferences.read(domain)
        self.assertEqual(current["Default Window Settings"], "Personal")
        self.assertEqual(current["unrelated"], True)
        self.assertEqual(set(current["Window Settings"]), {"Personal", "Clear Dark"})
        for name, profile in current["Window Settings"].items():
            self.assertEqual(profile["Font"], original["Window Settings"][name]["Font"])
            self.assertEqual(profile["keyMapBoundKeys"]["$000D"], "\x1b[13;2u")
            self.assertEqual(profile["keyMapBoundKeys"]["$0003"], "\x1b[13;2u")
        keys = current["Window Settings"]["Personal"]["keyMapBoundKeys"]
        self.assertEqual(keys["F704"], "custom")
        self.assertNotIn("@F702", keys)
        self.assertNotIn("@F703", keys)
        self.assertEqual(
            current["Window Settings"]["Clear Dark"]["keyMapBoundKeys"]["@F703"],
            "custom",
        )
        (backup,) = (marker.parent / "backups").iterdir()
        self.assertEqual(plistlib.loads(backup.read_bytes()), original)

        restore.restore_desktop(
            "terminal", self.source, self.home, preferences, once=True
        )
        self.assertEqual(preferences.writes, 1)

    def test_terminal_isolates_bad_font_archives_and_repairs_remaining_profiles(self):
        captured = plistlib.loads((self.source / "terminal.plist").read_bytes())
        raw = captured["Window Settings"]["Basic"]["Font"]
        valid = plistlib.loads(raw)
        valid["$objects"][2] = "Menlo"
        bad = [
            [],
            valid | {"$objects": None},
            valid | {"$top": {"root": plistlib.UID(99)}},
        ]
        for ref in [0, 99, 3]:
            archive = copy.deepcopy(valid)
            archive["$objects"][1]["NSName"] = plistlib.UID(ref)
            bad.append(archive)
        profiles = {
            str(i): {"Font": plistlib.dumps(value, fmt=plistlib.FMT_BINARY)}
            for i, value in enumerate(bad)
        }
        profiles["Unreadable"] = {"Font": b"bplist00broken"}
        profiles["Good"] = {"Font": plistlib.dumps(valid, fmt=plistlib.FMT_BINARY)}
        updated = restore.terminal_keybindings(profiles, raw)
        for name, profile in profiles.items():
            self.assertEqual(updated[name]["keyMapBoundKeys"]["$000D"], "\x1b[13;2u")
            if name != "Good":
                self.assertEqual(updated[name]["Font"], profile["Font"])
        self.assertEqual(plistlib.loads(updated["Good"]["Font"]), plistlib.loads(raw))
        self.assertEqual(restore.terminal_keybindings(updated, raw), updated)

    def test_terminal_all_fonts_and_navigation_preserve_profile_settings(self):
        captured = plistlib.loads((self.source / "terminal.plist").read_bytes())
        font = plistlib.loads(captured["Window Settings"]["Basic"]["Font"])
        for item in font["$objects"]:
            if isinstance(item, dict) and "NSName" in item:
                font["$objects"][item["NSName"].data] = "SFMonoTerminal-Regular"
                item["NSSize"] = 17.0
        profiles = {
            "Basic": {
                "Font": plistlib.dumps(font, fmt=plistlib.FMT_BINARY),
                "BackgroundColor": b"keep color",
                "keyMapBoundKeys": {"F704": "custom", "~F702": "old"},
            }
        }
        profiles["Personal"] = copy.deepcopy(profiles["Basic"])
        profiles["No font"] = {}
        original = copy.deepcopy(profiles)
        updated = restore.terminal_keybindings(
            profiles, captured["Window Settings"]["Basic"]["Font"]
        )
        self.assertEqual(updated["Personal"], updated["Basic"])
        self.assertIn(
            "MesloLGS-NF-Regular",
            plistlib.loads(updated["No font"]["Font"])["$objects"],
        )
        self.assertEqual(profiles, original)
        self.assertEqual(updated["Basic"]["BackgroundColor"], b"keep color")
        keys = updated["Basic"]["keyMapBoundKeys"]
        self.assertEqual(keys["F704"], "custom")
        self.assertEqual(keys["~F702"], "\x1bb")
        self.assertEqual(keys["~F703"], "\x1bf")
        repaired = plistlib.loads(updated["Basic"]["Font"])
        self.assertIn("MesloLGS-NF-Regular", repaired["$objects"])
        self.assertTrue(
            any(
                isinstance(item, dict) and item.get("NSSize") == 17.0
                for item in repaired["$objects"]
            )
        )
        self.assertEqual(restore.terminal_keybindings(updated), updated)

    def test_failed_restore_can_retry_without_completion_marker(self):
        preferences = FakePreferences()
        preferences.fail = True
        with self.assertRaises(RuntimeError):
            restore.restore_desktop(
                "terminal", self.source, self.home, preferences, once=True
            )
        self.assertFalse(
            (restore.state_directory(self.home) / "terminal-restored").exists()
        )
        preferences.fail = False
        restore.restore_desktop(
            "terminal", self.source, self.home, preferences, once=True
        )
        self.assertTrue(
            (restore.state_directory(self.home) / "terminal-restored").exists()
        )

    def test_dock_paths_skip_missing_and_preserve_other_preferences(self):
        source = Path(self.temporary.name) / "source"
        source.mkdir()
        applications = Path(self.temporary.name) / "Applications"
        managed = applications / "Example App.app"
        managed.mkdir(parents=True)
        original = Path(self.temporary.name) / "old/Example App.app"
        original.mkdir(parents=True)
        system_app = Path(self.temporary.name) / "System App.app"
        system_app.mkdir()
        items = [
            {"name": "Example", "path": str(original), "managed": True},
            {"name": "System", "path": str(system_app), "managed": False},
            {
                "name": "Missing",
                "path": str(applications / "Missing.app"),
                "managed": True,
            },
        ]
        (source / "dock.json").write_text(json.dumps(items))
        preferences = FakePreferences(
            {"com.apple.dock": {"persistent-others": ["Downloads"], "tilesize": 64}}
        )
        with patch.object(restore.subprocess, "run"):
            restore.restore_desktop(
                "dock", source, self.home, preferences, applications=applications
            )
        current = preferences.read("com.apple.dock")
        entries = current["persistent-apps"]
        self.assertEqual(len(entries), 2)
        self.assertEqual(
            entries[0]["tile-data"]["file-data"]["_CFURLString"], managed.as_uri() + "/"
        )
        self.assertEqual(current["persistent-others"], ["Downloads"])
        self.assertEqual(current["tilesize"], 64)
        managed.rmdir()
        self.assertEqual(
            restore.dock_entries(items, applications)[0]["tile-data"]["file-data"][
                "_CFURLString"
            ],
            original.as_uri() + "/",
        )

    def test_ghostty_selection_preserves_previous_handler_and_retries(self):
        apps = Path(self.temporary.name) / "Applications"
        preferences = Mock(spec=restore.Preferences)
        preferences.shell_handler.return_value = "com.apple.Terminal"

        def select(dry_run=False):
            restore.restore_desktop(
                "ghostty",
                self.source,
                self.home,
                preferences,
                once=True,
                dry_run=dry_run,
                applications=apps,
            )

        select()
        preferences.shell_handler.assert_not_called()
        binary = apps / "Ghostty.app/Contents/MacOS/ghostty"
        binary.parent.mkdir(parents=True)
        binary.touch()
        select(dry_run=True)
        preferences.set_shell_handler.assert_not_called()
        self.assertFalse(self.home.exists())
        with self.assertRaisesRegex(RuntimeError, "did not select"):
            select()
        backups = restore.state_directory(self.home) / "backups"
        self.assertEqual(
            next(backups.glob("*-shell-handler.txt")).read_text().strip(),
            "com.apple.Terminal",
        )
        target = "com.mitchellh.ghostty"
        preferences.shell_handler.side_effect = ["com.apple.Terminal", target, target]
        select()
        select()
        preferences.set_shell_handler.assert_called_with(target)
        self.assertEqual(preferences.set_shell_handler.call_count, 2)

    def test_empty_dock_does_not_write_or_mark_complete(self):
        source = Path(self.temporary.name) / "source"
        source.mkdir()
        (source / "dock.json").write_text("[]")
        preferences = FakePreferences()
        with self.assertRaisesRegex(RuntimeError, "No Dock applications"):
            restore.restore_desktop("dock", source, self.home, preferences, once=True)
        self.assertEqual(preferences.writes, 0)
        self.assertFalse(self.home.exists())

    def test_zed_setup_merges_jsonc_and_reports_pending_downloads(self):
        target = self.home / ".config/zed/settings.json"
        target.parent.mkdir(parents=True)
        target.write_text(
            '{// user comment\n"buffer_font_size": 19, "auto_install_extensions": {"extra": true},}'
        )
        extensions = [{"id": "nix", "version": "1"}]
        editors.setup_zed(extensions, self.home)
        value = json.loads(target.read_text())
        self.assertEqual(value["buffer_font_size"], 19)
        self.assertEqual(value["auto_install_extensions"], {"extra": True, "nix": True})
        with self.assertRaisesRegex(RuntimeError, "not installed yet"):
            editors.verify_zed(extensions, self.home)
        installed = (
            self.home
            / "Library/Application Support/Zed/extensions/installed/nix/extension.toml"
        )
        installed.parent.mkdir(parents=True)
        installed.touch()
        editors.verify_zed(extensions, self.home)

    def test_code_setup_keeps_installed_extensions_and_collects_failures(self):
        cli = Path(self.temporary.name) / "code"
        cli.touch(mode=0o700)
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            if "--list-extensions" in args:
                return subprocess.CompletedProcess(args, 0, "EXISTING.extension\n", "")
            return subprocess.CompletedProcess(
                args, int(args[-1] == "missing.extension")
            )

        with self.assertRaisesRegex(RuntimeError, "missing.extension"):
            editors.setup_code(
                [
                    {"id": x}
                    for x in [
                        "existing.extension",
                        "missing.extension",
                        "another.extension",
                    ]
                ],
                cli,
                run,
            )
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[-1][-1], "another.extension")

    def run_editor_setup(self, editor, *options):
        arguments = [
            "setup-editors",
            editor,
            "--source",
            str(self.source),
            "--home",
            str(self.home),
            *options,
        ]
        with (
            patch.object(sys, "argv", arguments),
            patch.object(editors.os, "geteuid", return_value=501),
        ):
            return editors.main()

    def test_editor_selection_only_seeds_selected_settings(self):
        for selected, other in [("code", "zed"), ("zed", "code")]:
            with self.subTest(editor=selected):
                self.home = Path(self.temporary.name) / selected
                with (
                    patch.object(editors, "setup_code") as code,
                    patch.object(editors, "setup_zed") as zed,
                ):
                    self.assertEqual(self.run_editor_setup(selected), 0)
                files = json.loads((self.source / "editor-files.json").read_text())
                self.assertTrue(
                    (self.home / files[f"{selected}-settings.json"]).is_file()
                )
                self.assertFalse((self.home / files[f"{other}-settings.json"]).exists())
                self.assertEqual(code.called, selected == "code")
                self.assertEqual(zed.called, selected == "zed")

    def test_unselected_editor_cannot_block_setup(self):
        self.home.mkdir()
        (self.home / ".config").write_text("Cannot create Zed settings under this file")
        with patch.object(editors, "setup_code") as setup:
            self.assertEqual(self.run_editor_setup("code"), 0)
        setup.assert_called_once()

    def test_all_editors_continue_after_seeding_failure(self):
        self.home.mkdir()
        (self.home / "Library").write_text(
            "Cannot create VS Code settings under this file"
        )
        with (
            patch.object(editors, "setup_code") as code,
            patch.object(editors, "setup_zed") as zed,
        ):
            self.assertEqual(self.run_editor_setup("all"), 1)
        code.assert_not_called()
        zed.assert_called_once()
        self.assertTrue((self.home / ".config/zed/settings.json").is_file())

    def test_editor_verification_does_not_seed_settings(self):
        with patch.object(editors, "verify_zed") as verify:
            self.assertEqual(self.run_editor_setup("zed", "--verify"), 0)
        verify.assert_called_once()
        self.assertFalse(self.home.exists())

    def test_developer_tools_require_full_xcode_and_completed_first_launch(self):
        def run(args, **kwargs):
            outputs = {
                "-p": "/Applications/Xcode.app/Contents/Developer",
                "--show-sdk-path": "/sdk",
                "clang": "/clang",
            }
            return subprocess.CompletedProcess(
                args, 0, outputs.get(args[-1], "ready"), ""
            )

        self.assertEqual(development.verify(run, lambda _: True), 0)

        def incomplete(args, **kwargs):
            if "-checkFirstLaunchStatus" in args:
                return subprocess.CompletedProcess(args, 1, "", "")
            return run(args, **kwargs)

        self.assertEqual(development.verify(incomplete, lambda _: True), 1)

        def clt_only(args, **kwargs):
            if args[-1] == "-p":
                return subprocess.CompletedProcess(
                    args, 0, "/Library/Developer/CommandLineTools", ""
                )
            return run(args, **kwargs)

        self.assertEqual(development.verify(clt_only, lambda _: True), 1)

    def test_captured_terminal_is_valid_binary_plist(self):
        captured = plistlib.loads((self.source / "terminal.plist").read_bytes())
        self.assertIn(captured["Startup Window Settings"], captured["Window Settings"])
        for name, profile in captured["Window Settings"].items():
            for key in profile.get("keyMapBoundKeys", {}):
                self.assertFalse(key.startswith("@"), (name, key))


if __name__ == "__main__":
    unittest.main()
