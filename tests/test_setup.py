"""Test bootstrap control flow with fake installers and developer tools."""

import os
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts/setup.sh"

STORE_OVERRIDES = {
    "NIX_CONFIG": "store = local",
    "NIX_CONF_DIR": "/project/etc",
    "NIX_DAEMON_SOCKET_PATH": "/project/socket",
    "NIX_REMOTE": "local",
    "NIX_STATE_DIR": "/project/state",
    "NIX_USER_CONF_FILES": "/project/nix.conf",
}

# Both clients must reach the system daemon even inside a project shell.
DAEMON_PROBE = r"""
echo "store remote=${NIX_REMOTE:-unset}" >> "$TEST_ROOT/calls"
[[ $NIX_REMOTE == daemon && $NIX_CONF_DIR == "$TEST_ROOT/etc/nix" &&
    -z ${NIX_USER_CONF_FILES-unset} && -z $NIX_CONFIG &&
    -z $NIX_DAEMON_SOCKET_PATH && -z $NIX_STATE_DIR ]] || exit 89
if [[ ${NIX_PING_STATUS:-0} != 0 ]]; then
    echo "connection failure"
    echo "socket unavailable" >&2
elif [[ ${0##*/} == nix ]]; then
    if [[ -n ${STORE_WARNING:-} ]]; then echo "$STORE_WARNING" >&2; fi
    if [[ "$*" == 'store info --json' ]]; then
        echo '{"url":"daemon","version":"2.35.6","trusted":false}'
    else
        printf 'Store URL: daemon\nVersion: 2.35.6\nTrusted: 0\n' >&2
    fi
fi
exit "${NIX_PING_STATUS:-0}"
"""

# Every system probe/installer is mocked. Only Bash and temporary-file utilities
# run for real, so these tests also work on Linux without Nix or Apple tools.
MOCKS = r"""
record() { printf '%s\n' "$*" >> "$TEST_ROOT/calls"; }
uname() {
    if [[ $1 == -s ]]; then printf '%s\n' "${TEST_OS:-Darwin}";
    else printf '%s\n' "${TEST_ARCH:-arm64}"; fi
}
id() { printf '%s\n' "${TEST_UID:-501}"; }
xcrun() { record "xcrun $*"; [[ -e "$TEST_ROOT/tools-ready" ]]; }
git() { record "git $*"; return 0; }
make() { record "make $*"; return 0; }
xcode-select() {
    record "xcode-select $*"
    if [[ $1 == -p ]]; then return "${SELECTED_STATUS:-1}"; fi
    return "${TOOLS_INSTALL_STATUS:-0}"
}
sleep() {
    record "sleep $*"
    if [[ $1 == 2 && ${DELAY:-0} == 1 ]]; then touch "$TEST_ROOT/$determinate_service"; fi
    if [[ ${TOOLS_NEVER_READY:-0} == 0 ]]; then
        touch "$TEST_ROOT/tools-ready"
    fi
}
nix_root=$TEST_ROOT/nix
profiles=$nix_root/profiles
nix_client=$profiles/default/bin/nix
nixd=$TEST_ROOT/nixd
etc=$TEST_ROOT/etc
daemons=$TEST_ROOT/daemons
current_system=$TEST_ROOT/current
local_client=$TEST_ROOT/flox/nix
command() {
    if [[ "$*" == '-v nix' ]]; then
        [[ -n ${SHADOW:-} ]] || return 1
        echo "$local_client"
    else
        builtin command "$@"
    fi
}
type() { echo "nix is $nix_client"; }
apple() {
    local signer='Developer ID Installer: Determinate Systems, Inc. (X3JQ4VPJZ6)'
    if [[ $1 != awk ]]; then record "$*"; fi
    case "${1##*/} ${2:-}" in
        'awk '*) shift; awk "$@" ;;
        'mount ')
            local disk=disk1
            if [[ -f $TEST_ROOT/installed ]]; then disk=${NEW_VOLUME:-disk1}; fi
            printf '/dev/disk0 on / (apfs, local)\n'
            printf '/dev/%s on %s (%s, local)\n' "$disk" "$nix_root" "${FS:-apfs}" ;;
        'curl '*)
            if [[ ${DOWNLOAD_STATUS:-0} != 0 ]]; then return "$DOWNLOAD_STATUS"; fi
            while [[ $1 != --output ]]; do shift; done
            echo package > "$2" ;;
        'spctl '*)
            printf '%s\n' "${ORIGIN-origin=$signer}"
            return "${ASSESS_STATUS:-0}" ;;
        'pkgutil --check-signature')
            printf '%s\n' "${SIGNATURE-    1. $signer}"
            return "${SIGNATURE_STATUS:-0}" ;;
        'pkgutil --file-info') echo "com.floxdev.flox" ;;
        'pkgutil --pkg-info') [[ $3 == com.floxdev.flox || -f $TEST_ROOT/receipt ]] ;;
        'launchctl print') [[ -f $TEST_ROOT/${3#system/} ]] ;;
        *) return 99 ;;
    esac
}
as_root() {
    record "root $*"
    case "$1" in
        /usr/bin/mktemp)
            if [[ $3 == /var/root/nix-macos-setup.* ]]; then
                mktemp -d "$TEST_ROOT/stage.XXXXXX"
            else
                mktemp -d "$TEST_ROOT/system.XXXXXX"
            fi ;;
        /usr/bin/tee)
            cat > "$2"
            if [[ ${SUBSTITUTE:-0} == 1 ]]; then echo altered > "$2"; fi ;;
        /usr/sbin/spctl|/usr/sbin/pkgutil)
            [[ $(cat "${!#}") == package ]] || return 1
            apple "$@" ;;
        /bin/rm) [[ $3 == "$TEST_ROOT"/stage.*/Determinate.pkg ]] && rm -f "$3" ;;
        /bin/rmdir) [[ $2 == "$TEST_ROOT"/stage.* ]] && rmdir "$2" ;;
        /usr/bin/tar)
            if [[ ${BACKUP_FAIL:-0} == 1 ]]; then return 62; fi
            shift; tar "$@" ;;
        /bin/cp) shift; cp "$@" ;;
        /usr/bin/cmp) shift; cmp "$@" ;;
        /usr/sbin/installer)
            [[ $3 == "$TEST_ROOT"/stage.*/Determinate.pkg && -s $3 ]] || return 66
            if [[ ${INSTALL_STATUS:-0} != 0 ]]; then return "$INSTALL_STATUS"; fi
            if [[ ${INSTALL_NO_NIX:-0} == 1 ]]; then return; fi
            mkdir -p "$profiles/default/bin" "$etc/nix" "$nix_root/store"
            cp "$TEST_ROOT/client" "$nix_client"
            rm -f "$etc/nix/nix.conf" "$TEST_ROOT/$upstream_service" "$TEST_ROOT/upstream"
            touch "$etc/nix/nix.conf" "$TEST_ROOT/installed" "$nixd"
            chmod +x "$nixd"
            if [[ ${DELAY:-0} == 0 ]]; then touch "$TEST_ROOT/$determinate_service"; fi ;;
        *) return 97 ;;
    esac
}
"""


class SetupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "tools-ready").touch()
        self.client = self.root / "nix/profiles/default/bin/nix"
        self.upstream_store = self.client.with_name("nix-store")
        self.client.parent.mkdir(parents=True)
        self.config = self.root / "etc/nix/nix.conf"
        self.config.parent.mkdir(parents=True)
        self.config.touch()
        self.nixd = self.root / "nixd"
        self.nixd.touch(mode=0o755)
        self.service = self.root / "systems.determinate.nix-daemon"
        self.service.touch()
        self.old_service = self.root / "org.nixos.nix-daemon"
        self.records = self.root / ".local/state/nix-macos-config/nix-migrations"
        script = r"""#!/bin/bash
echo "nix $*" >> "$TEST_ROOT/calls"
if [[ "$*" == --version ]]; then
    if [[ -e $TEST_ROOT/upstream ]]; then
        echo "${UPSTREAM_VERSION:-nix (Nix) 2.35.2}"
    else
        echo "${VERSION:-nix (Determinate Nix 3.25.0) 2.35.2}"
    fi
    exit "${NIX_VERSION_STATUS:-0}"
fi
[[ ! -e $TEST_ROOT/upstream && ( "$*" == 'store info' || "$*" == 'store info --json' ) ]] || exit 88
"""
        for file in [self.client, self.root / "client"]:
            file.write_text(script + DAEMON_PROBE)
            file.chmod(0o755)

    def fresh(self):
        shutil.rmtree(self.root / "nix")
        self.config.unlink()
        self.config.parent.rmdir()
        self.service.unlink()
        self.nixd.unlink()

    def upstream(self):
        (self.root / "upstream").touch()
        self.upstream_store.write_text(
            r"""#!/bin/bash
echo "nix-store $*" >> "$TEST_ROOT/calls"
"""
            + DAEMON_PROBE
        )
        self.upstream_store.chmod(0o755)
        self.service.rename(self.old_service)
        self.nixd.unlink()
        (self.root / "nix/store").mkdir()
        (self.root / "daemons").mkdir()
        (self.root / "daemons/org.nixos.nix-daemon.plist").touch()
        (self.root / "current").symlink_to(self.root / "nix/store")
        self.config.unlink()
        managed = self.root / "etc/static/nix/nix.conf"
        managed.parent.mkdir(parents=True)
        managed.write_bytes(b"private configuration")
        self.config.symlink_to(managed)

    def run_setup(self, body="main", **variables):
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.root),
            "TEST_ROOT": str(self.root),
            "TMPDIR": str(self.root),
        }
        env.update(variables)
        result = subprocess.run(
            [
                "/bin/bash",
                "--noprofile",
                "--norc",
                "-c",
                f"source {shlex.quote(str(SCRIPT))}\n{MOCKS}\n{body}",
            ],
            check=False,
            env=env,
            text=True,
            capture_output=True,
            timeout=10,
        )
        calls = self.root / "calls"
        self.calls = calls.read_text() if calls.exists() else ""
        return result

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def assert_no_install(self):
        self.assertNotIn("curl ", self.calls)
        self.assertNotIn("installer ", self.calls)
        self.assertNotIn("xcode-select --install", self.calls)

    def test_existing_installations_are_reused_on_repeated_runs(self):
        for _ in range(2):
            result = self.run_setup()
            self.assert_success(result)
            self.assert_no_install()
            self.assertIn("nix --version", self.calls)
            self.assertIn("nix store info --json\nstore remote=daemon\n", self.calls)
            self.assertNotIn("--store", self.calls)
            self.assertIn("Setup complete", result.stdout)
            self.assertNotIn("Trusted:", result.stdout + result.stderr)

    def test_check_selects_daemon_only_for_probe_and_accepts_untrusted_user(self):
        unchanged = "\n".join(
            f'[[ "${key}" == {shlex.quote(value)} ]]'
            for key, value in STORE_OVERRIDES.items()
        )
        result = self.run_setup(f"main --check-nix\n{unchanged}", **STORE_OVERRIDES)
        self.assert_success(result)
        self.assertIn("nix store info\nstore remote=daemon\n", self.calls)
        self.assertIn("Trusted: 0", result.stderr)
        self.assertIn(str(self.client), result.stdout)
        self.assert_no_install()

    def test_quiet_check_is_silent_except_for_warnings(self):
        result = self.run_setup(
            "main --check-nix-quiet", TEST_UID="0", **STORE_OVERRIDES
        )
        self.assert_success(result)
        self.assertEqual(result.stdout + result.stderr, "")
        self.assertEqual(
            self.calls.count("nix store info --json\nstore remote=daemon\n"), 1
        )
        result = self.run_setup(
            "main --check-nix-quiet", SHADOW="1", STORE_WARNING="warning: probe"
        )
        self.assert_success(result)
        self.assertEqual(result.stdout, "")
        self.assertIn("PATH selects", result.stderr)
        self.assertIn("warning: probe", result.stderr)
        self.assertNotIn("Store URL:", result.stderr)
        self.assert_no_install()

    def test_quiet_check_preserves_failure_output_and_status_without_retry(self):
        result = self.run_setup("main --check-nix-quiet", NIX_PING_STATUS="42")
        self.assertEqual(result.returncode, 42)
        self.assertEqual(self.calls.count("nix store info"), 1)
        self.assertIn("connection failure", result.stderr)
        self.assertIn("socket unavailable", result.stderr)
        self.assert_no_install()

    def test_missing_nix_is_downloaded_installed_and_verified(self):
        self.fresh()
        result = self.run_setup()
        self.assert_success(result)
        self.assertNotIn("Trusted:", result.stdout + result.stderr)
        self.assertIn(
            "https://install.determinate.systems/determinate-pkg/stable/Universal",
            self.calls,
        )
        self.assertIn("installer -pkg", self.calls)
        self.assertLess(
            self.calls.index("root /usr/sbin/pkgutil --check-signature"),
            self.calls.index("installer -pkg"),
        )
        self.assertIn("nix --version", self.calls)
        self.assertEqual(list(self.root.glob("nix-macos-setup.*")), [])
        self.assertEqual(list(self.root.glob("stage.*")), [])

    def test_download_substitution_fails_recheck_in_private_staging(self):
        self.fresh()
        result = self.run_setup(SUBSTITUTE="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("root /usr/sbin/spctl", self.calls)
        self.assertNotIn("installer -pkg", self.calls)
        self.assertEqual(list(self.root.glob("stage.*")), [])
        self.assertEqual(list(self.root.glob("nix-macos-setup.*")), [])

    def test_download_failure_never_executes_installer(self):
        self.fresh()
        result = self.run_setup(DOWNLOAD_STATUS="22")
        self.assertEqual(result.returncode, 22, result.stderr)
        self.assertNotIn("installer ", self.calls)
        self.assertNotIn("Setup complete", result.stdout)
        self.assertEqual(list(self.root.glob("nix-macos-setup.*")), [])

    def test_installer_failure_cleans_up_and_propagates(self):
        self.fresh()
        result = self.run_setup(INSTALL_STATUS="42")
        self.assertEqual(result.returncode, 42, result.stderr)
        self.assertNotIn("nix --version", self.calls)
        self.assertEqual(list(self.root.glob("nix-macos-setup.*")), [])
        self.assertEqual(list(self.root.glob("stage.*")), [])

    def test_installer_success_without_executable_is_failure(self):
        self.fresh()
        result = self.run_setup(INSTALL_NO_NIX="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing", result.stderr)

    def test_partial_installation_is_not_overwritten(self):
        self.fresh()
        (self.root / "nix").mkdir()
        (self.root / "nix/receipt.json").touch()
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Setup will not reinstall", result.stderr)
        self.assert_no_install()

    def test_bare_mount_point_stops_fresh_install(self):
        self.fresh()
        (self.root / "nix").mkdir()
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assert_no_install()

    def test_broken_existing_nix_or_daemon_is_not_reinstalled(self):
        for variable in ("NIX_VERSION_STATUS", "NIX_PING_STATUS"):
            with self.subTest(variable=variable):
                result = self.run_setup(**{variable: "7"})
                self.assertEqual(result.returncode, 7, result.stderr)
                self.assert_no_install()
                self.assertNotIn("Setup complete", result.stdout)

    def test_missing_developer_tools_waits_for_installation(self):
        (self.root / "tools-ready").unlink()
        result = self.run_setup()
        self.assert_success(result)
        self.assertIn("xcode-select --install", self.calls)
        self.assertLess(self.calls.index("sleep 10"), self.calls.index("nix --version"))

    def test_unusable_selected_tools_are_preserved(self):
        (self.root / "tools-ready").unlink()
        result = self.run_setup(SELECTED_STATUS="0")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("selected Apple developer tools", result.stderr)
        self.assert_no_install()
        self.assertNotIn("nix --version", self.calls)

    def test_developer_tools_installer_failure_stops_setup(self):
        (self.root / "tools-ready").unlink()
        result = self.run_setup(TOOLS_INSTALL_STATUS="4")
        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertNotIn("nix --version", self.calls)

    def test_cancelled_developer_tools_installation_times_out(self):
        (self.root / "tools-ready").unlink()
        result = self.run_setup(TOOLS_NEVER_READY="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("still unavailable", result.stderr)
        self.assertNotIn("nix --version", self.calls)

    def test_wrong_platform_or_root_is_rejected_before_work(self):
        for variables in (
            {"TEST_OS": "Linux"},
            {"TEST_ARCH": "x86_64"},
            {"TEST_UID": "0"},
        ):
            with self.subTest(variables=variables):
                result = self.run_setup(**variables)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.calls, "")

    def test_upstream_requires_explicit_migration(self):
        self.upstream()
        for body in ("main", "main --check-nix", "main --check-nix-quiet"):
            result = self.run_setup(body, UPSTREAM_VERSION="nix 2.31.2")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("make migrate-nix", result.stderr)
            self.assertNotIn("nix-store ", self.calls)
            self.assert_no_install()
            self.assertFalse(self.records.exists())

    def test_upstream_without_nix_darwin_can_migrate(self):
        self.upstream()
        (self.root / "current").unlink()
        self.config.unlink()
        self.config.write_bytes(b"upstream settings")
        result = self.run_setup("main --migrate-nix", **STORE_OVERRIDES)
        self.assert_success(result)
        self.assertIn("Trusted: 0", result.stderr)
        query = (
            f"nix-store --query --hash {self.root}/nix/profiles/default\n"
            "store remote=daemon\n"
        )
        self.assertLess(
            self.calls.index(query), self.calls.index("root /usr/bin/mktemp")
        )
        self.assertLess(
            self.calls.index("installer -pkg"),
            self.calls.index("nix store info\nstore remote=daemon\n"),
        )
        self.assertNotIn("--store", self.calls)
        self.assertNotIn("darwin-rebuild", self.calls)
        self.assertFalse((self.root / "current").exists())

    def test_unknown_configuration_symlink_is_preserved(self):
        self.upstream()
        self.config.unlink()
        custom = self.root / "other"
        custom.write_text("keep")
        self.config.symlink_to(custom)
        result = self.run_setup("main --migrate-nix")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.config.readlink(), custom)
        self.assertEqual(custom.read_text(), "keep")
        self.assert_no_install()

    def test_missing_upstream_store_client_stops_before_backup(self):
        self.upstream()
        self.upstream_store.unlink()
        result = self.run_setup("main --migrate-nix")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(self.upstream_store), result.stderr)
        self.assertFalse(self.records.exists())
        self.assert_no_install()

    def test_upstream_daemon_failure_stops_before_backup(self):
        self.upstream()
        result = self.run_setup("main --migrate-nix", NIX_PING_STATUS="7")
        self.assertEqual(result.returncode, 7)
        self.assertFalse(self.records.exists())
        self.assert_no_install()

    def test_non_apfs_volume_stops_before_backup(self):
        self.upstream()
        result = self.run_setup("main --migrate-nix", FS="hfs")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("APFS volume", result.stderr)
        self.assertFalse(self.records.exists())
        self.assert_no_install()

    def test_migration_preserves_links_and_bytes_and_rerun_is_read_only(self):
        self.upstream()
        dotfile = self.root / ".zshrc"
        dotfile.write_bytes(b"custom\xff")
        result = self.run_setup("main --migrate-nix", SHADOW="1")
        self.assert_success(result)
        self.assertIn("Flox detected", result.stderr)
        self.assertIn("PATH selects", result.stderr)
        self.assertNotIn("private configuration", result.stdout + result.stderr)
        (backup,) = self.records.iterdir()
        (system,) = self.root.glob("system.*")
        self.assertEqual(backup.stat().st_mode & 0o777, 0o700)
        self.assertEqual((backup / ".zshrc").read_bytes(), dotfile.read_bytes())
        self.assertEqual((system / "nix.conf").read_bytes(), b"private configuration")
        self.assertIn(str(system), (backup / "manifest").read_text())
        self.assertLess(self.calls.index("tar -tf"), self.calls.index("curl "))
        self.assertNotIn("darwin-rebuild", self.calls)
        (self.root / "calls").unlink()
        self.assert_success(self.run_setup("main --migrate-nix"))
        self.assert_no_install()
        self.assertNotIn("nix-store ", self.calls)
        self.assertNotIn("root ", self.calls)
        self.assertEqual(list(self.records.iterdir()), [backup])

    def test_migration_failure_preserves_existing_backups_and_retries(self):
        self.upstream()
        for key, code in (("BACKUP_FAIL", 62), ("INSTALL_STATUS", 130)):
            result = self.run_setup(
                "main --migrate-nix", **{key: "1" if code == 62 else "130"}
            )
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertTrue(self.config.is_symlink())
            if code == 62:
                self.assert_no_install()
        self.assert_success(self.run_setup("main --migrate-nix"))
        self.assertEqual(len(list(self.records.iterdir())), 3)

    def test_refuses_changed_volume_after_migration(self):
        self.upstream()
        result = self.run_setup("main --migrate-nix", NEW_VOLUME="disk2")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("mount changed", result.stderr)

    def test_fresh_or_mixed_installation_cannot_be_migrated(self):
        self.upstream()
        (self.root / "receipt").touch()
        self.assertNotEqual(self.run_setup("main --migrate-nix").returncode, 0)
        self.client.unlink()
        self.assertNotEqual(self.run_setup("main --migrate-nix").returncode, 0)
        self.assertFalse(self.records.exists())
        self.assert_no_install()

    def test_checks_require_both_client_and_exclusive_service(self):
        for version in ("unexpected", "nix (Nix) 2.34.8"):
            result = self.run_setup("main --check-nix", VERSION=version)
            self.assertNotEqual(result.returncode, 0)
        self.old_service.touch()
        for mode in ("--check-nix", "--check-nix-quiet"):
            result = self.run_setup(f"main {mode}")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Both upstream and Determinate", result.stderr)
        self.old_service.unlink()
        self.service.unlink()
        for mode in ("--check-nix", "--check-nix-quiet"):
            self.assertNotEqual(self.run_setup(f"main {mode}").returncode, 0)
        self.assertNotIn("xcrun", self.calls)
        self.assert_no_install()

    def test_bad_signing_identity_or_assessment_cannot_reach_sudo(self):
        self.fresh()
        origin = "origin=Developer ID Installer: Example (X3JQ4VPJZ6)"
        for variables in (
            {"ORIGIN": ""},
            {"ORIGIN": origin + "\n" + origin},
            {"ORIGIN": origin.replace("X3JQ4VPJZ6", "UNEXPECTED")},
            {"SIGNATURE": "1. Developer ID Installer: Example (WRONG)"},
            {"SIGNATURE_STATUS": "1"},
            {"ASSESS_STATUS": "1"},
        ):
            with self.subTest(variables=variables):
                result = self.run_setup(**variables)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("root ", self.calls)
                self.assertEqual(list(self.root.glob("nix-macos-setup.*")), [])

    def test_startup_delay_and_timeout(self):
        self.fresh()
        self.assert_success(self.run_setup(DELAY="1"))
        self.assertEqual(self.calls.count("sleep 2"), 1)
        self.fresh()
        result = self.run_setup(DELAY="timeout")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls.count("sleep 2"), 16)

    def test_installer_leaving_upstream_client_is_failure(self):
        self.fresh()
        result = self.run_setup(VERSION="nix (Nix) 2.35.2")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Setup complete", result.stdout)


if __name__ == "__main__":
    unittest.main()
