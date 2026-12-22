# macOS Nix configuration

This configuration uses Determinate Nix, nix-darwin and Home Manager on Apple
Silicon Macs. The standard desktop profile is `mac`. The
[lightweight desktop](#lightweight-app-profile) and
[GitHub Actions runner](#native-github-actions-runner) use the same Nix
installation.

## Bootstrap prerequisites

Use **Determinate Nix** for all three profiles. The
[official Darwin module](https://docs.determinate.systems/guides/nix-darwin/)
disables nix-darwin's own Nix management. The separately installed macOS package
supplies Nix and Determinate Nixd.

| Starting point                                      | First step                                                              |
| --------------------------------------------------- | ----------------------------------------------------------------------- |
| Fresh Apple Silicon Mac                             | Run `make setup` as your normal user with administrator access.         |
| Working Determinate installation                    | Run `make setup` to check prerequisites without upgrading.              |
| Upstream multi-user Nix, with or without nix-darwin | Follow [Migrate upstream Nix in place](#migrate-upstream-nix-in-place). |
| Incomplete installation or multiple active daemons  | Stop and use [Migration troubleshooting](#migration-troubleshooting).   |

### Set up the standard desktop

1. Open a native Terminal window in the repository root. Run `id -un` and set
   `username` in [host.nix](host.nix) to that existing account. Check the home
   directory if it differs from `/Users/<username>`. Review
   [settings/git.json](settings/git.json) for your identity. Preserve the
   compatibility version on an existing nix-darwin system.
2. Run `make setup` without sudo. If Apple’s Make launcher is unavailable, run
   `/bin/bash scripts/setup.sh` instead. Complete the Command Line Tools dialog
   if prompted. Setup reuses an existing Determinate installation.
3. Open a new Terminal window after installation and return to the repository.
   Sign in to the Mac App Store for [Xcode](#xcode-and-apple-developer-tools).
4. Run these commands one at a time. Stop on the first failure.

```sh
make check-nix
make test-nix
make build
make install
```

Only `make install` activates the configuration. Open a new terminal afterwards
and [verify the installation](#verify-the-installation). See
[Build and activate](#build-and-activate) for other profiles and the changes
activation makes.

### What setup checks

Setup checks Git, Make, clang, and the macOS SDK. A fresh installation uses
[Determinate.pkg](https://install.determinate.systems/determinate-pkg/stable/Universal).
Setup checks Gatekeeper's assessment and the package's signing certificate
against Determinate's Apple team ID `X3JQ4VPJZ6`. It then uses sudo to stage a
private root-owned copy and repeats both checks on that copy immediately before
installation. Both setup and migration use the
[official deployment endpoint and signing identity](https://docs.determinate.systems/guides/mdm/).
Neither operation disables Gatekeeper.

Setup waits up to 30 minutes for Apple's tools dialog. Ctrl-C cancels the wait.
If selected tools are unusable, complete Xcode first launch or repair the
selection before retrying. Setup leaves the flake and lockfile alone. Activation
handles Homebrew, configured tools and apps, Xcode first launch, and Rosetta
where needed. Editor extension setup remains separate.

`make check-nix` displays the default client version and store diagnostics. It
checks the exclusive Determinate service, configuration ownership and daemon
access without evaluating the flake. Routine Make commands run the same checks
and print only a readiness line on success. The activation guard is silent on
success. Warnings and failures remain visible in all modes. Make uses
`/nix/var/nix/profiles/default/bin/nix` and puts its directory first for the
monitor's child build. Determinate has
[stable flakes and CLI commands](https://manual.determinate.systems/release-notes-determinate/changes.html).
Seeing only `provenance` in `nix config show experimental-features` is fine. A
successful store check showing `Trusted: 0` is normal for a regular user. Leave
personal feature and trust settings unchanged. During activation the
[pinned darwin-rebuild launcher](https://github.com/nix-darwin/nix-darwin/blob/c3e90c89649b07d1a96e4b9dd6cd0d6e44b91a74/pkgs/nix-tools/darwin-rebuild.sh#L154)
still supplies its own compatibility flags internally.

## Files

| File                    | Purpose                                                             |
| ----------------------- | ------------------------------------------------------------------- |
| `host.nix`              | Account, Apple Silicon platform, compatibility version              |
| `flake.nix`             | Flake inputs and named macOS configurations                         |
| `darwin-host.nix`       | Shared host identity and Determinate integration                    |
| `github-runner.nix`     | Native Apple Silicon GitHub Actions host dependencies               |
| `configuration.nix`     | Persistent packages, shell integration, Homebrew management         |
| `home.nix`              | Home Manager: Zsh, Git, writable settings seeding, restore commands |
| `desktop.nix`           | Captured appearance, locale, Dock, and trackpad preferences         |
| `settings/`             | Live Mac settings snapshot, profiles, and extension inventories     |
| `scripts/`              | Nix bootstrap, migration, settings, editor and tool checks          |
| `android.nix`           | Android SDK setup, shell paths and Java runtimes                    |
| `mac-apps.nix`          | Shared inventory: app URLs, hashes, formats, and exceptions         |
| `app-installation.nix`  | Installs missing native app bundles and PKG products                |
| `pkgs/mk-macos-app.nix` | Shared DMG/ZIP app and embedded PKG builder                         |
| `pkgs/app-sources.nix`  | Fixed-output downloads from the inventory                           |
| `pkgs/macos-apps.nix`   | Enabled Apple Silicon app packages                                  |
| `flake.lock`            | Generated on your Mac; exact input revisions                        |

Nix manages CLI tools and system configuration. GUI apps are writable native
installations. Homebrew manages selected packages with automatic removal
disabled.

## Native GitHub Actions runner

Use the `github-runner` profile on a dedicated Apple Silicon Mac. It supplies
native tools for TitanMesh, StrataCore and FrameForge CI. Bison and Flex build
the native SDKs. The GitHub CLI supports release uploads. Each workflow selects
its own Rust, Python and JavaScript tools. The profile also installs Mole, The
Unarchiver and Zed.

Configure the existing service account in `host.nix`. For an upstream Nix
runner, pause jobs and [migrate in place](#migrate-upstream-nix-in-place) first.
On a new runner, run the following from this checkout.

```sh
make setup
make check-nix
make test-nix
make build PROFILE=github-runner
make install PROFILE=github-runner
```

On macOS 15.5 or later, the runner profile grants all apps local network access
to `192.168.0.0/16` on Ethernet and Wi-Fi. Restart the Mac after first applying
this exception so macOS loads it.

The scheduler's worker installer captures PATH for each LaunchAgent. Put
`/nix/var/nix/profiles/default/bin` first for Nix, then
`/run/current-system/sw/bin` ahead of `/usr/bin` for the other tools. A profile
switch updates the tools behind that stable path. Use the scheduler's idle
worker update procedure if an existing LaunchAgent needs a new PATH.
[Worker installation and updates](https://github.com/OpenSpeleo/ci-configuration/blob/master/docs/START.md)

After activation, verify command resolution in a scheduled job with
`type -a bison flex gh`. FrameForge exercises its own FFmpeg SDK against a
checked-in media fixture. Runner activation checks the Metal compiler and
library tool as the configured CI user after Xcode first launch. If either check
fails, it downloads the Metal Toolchain for the selected Xcode and rechecks both
tools. In a scheduled job, verify the same environment with
`xcrun --sdk macosx metal --version` and `xcrun --sdk macosx --find metallib`.

For an existing permanent FalconDev service installed with `svc.sh`, the service
reads `.path` from its installation directory. Update it as the service account
while that runner is idle.

```sh
./svc.sh stop
printf '%s\n' "$HOME/.cargo/bin:/nix/var/nix/profiles/default/bin:/run/current-system/sw/bin:/usr/bin:/bin:/usr/sbin:/sbin" > .path.new && mv .path.new .path
./svc.sh start
```

The runner's Home Manager generation leaves Git configuration to the service
account. On a switch from a desktop profile, Home Manager removes its previous
`~/.gitconfig` link along with other retired desktop links. A personal regular
`~/.gitconfig` stays in place.

## Lightweight app profile

Use these targets to build or activate with only Zed, GitKraken, Chrome, Mole,
The Unarchiver, Tailscale, and LuLu from `mac-apps.nix`:

```sh
make build-light
make install-light
```

`build-light` builds `.#darwinConfigurations.lightweight.system`;
`install-light` builds and switches to `.#lightweight`. Excluded vendor apps are
absent from both installation manifests and the system build dependencies, so
these targets do not download them. Existing installed apps are preserved. Blaze
is also excluded. Other CLI tools, Homebrew declarations, Android SDK, and
settings remain the same as `mac`. Individual app package outputs remain
available for explicit builds.

`make build` and `make install` still select the full `mac` configuration. The
shared recipes also accept `PROFILE=lightweight`.

## Migrate upstream Nix in place

[Determinate's macOS migration procedure](https://docs.determinate.systems/guides/migrating-from-upstream-nix/)
uses the package directly. It is designed to
[keep the existing store and profiles](https://docs.determinate.systems/troubleshooting/nix-disappeared-from-macos/).
**Do not uninstall Nix first.** A Mac running upstream Nix can migrate without
ever having activated nix-darwin. The previous Darwin generation checks apply
only when one exists.

### 1. Inspect the target Mac

Finish active builds, pause scheduled jobs, and make a current system backup.
Run these checks on the Mac you intend to migrate. Keep the terminal open until
you verify the new installation.

```sh
id -un
uname -m
type -a nix
/nix/var/nix/profiles/default/bin/nix --version
ls -ld /nix/store /etc/nix/nix.conf
diskutil info /nix
pkgutil --file-info /usr/local/bin/nix
```

A missing optional `/usr/local/bin/nix` is fine. If the client belongs to
`com.floxdev.flox`, preserve Flox and its shared store. A Flox uninstaller can
remove Nix and the store. Do not use it to resolve a PATH conflict. A receipt in
`/nix` tells you about the installer. Identify the distribution from the default
client's version output.

Optionally record existing Homebrew packages and services if Brew is installed.
These records do not include application data.

```bash
migration_backup=$(mktemp -d "$HOME/nix-migration-backup.XXXXXX")
HOMEBREW_NO_AUTO_UPDATE=1 brew bundle dump --file="$migration_backup/Brewfile"
brew list --versions > "$migration_backup/brew-versions.txt"
brew services list > "$migration_backup/brew-services.txt"
for migration_file in "$HOME/.zshenv" "$HOME/.zprofile" "$HOME/.zshrc"; do
  if [ -f "$migration_file" ]; then
    /bin/cp -p "$migration_file" "$migration_backup/"
  fi
done
printf 'Migration records: %s\n' "$migration_backup"
```

The backup directory is private and outside this repository. Keep it while
migrating. The Brewfile records installed items; it does not pin their old
versions for an exact restore.

### 2. Convert the existing installation

Run as your normal account. This is the only repository command that converts
upstream Nix.

```sh
make migrate-nix
```

The command requires working developer tools, a functioning upstream multi-user
daemon, a standard default profile, and an APFS volume at `/nix`. Before backing
up, it uses the upstream profile's
[`nix-store --query --hash`](https://nix.dev/manual/nix/2.31/command-ref/nix-store/query.html)
to check that the daemon can resolve the default profile. A missing client or
failed query stops migration before download. It records the volume, default
client version, alternate client locations, receipts and profile links without
running other clients. It backs up user and system configuration, verifies the
signed package, installs it in place, then checks the new service, store mount
and any existing Darwin generation. It stops before building or activating.
Repeating it with a healthy Determinate installation only verifies the
installation.

Keep the printed backup paths private. Each attempt has a new directory in
`~/.local/state/nix-macos-config/nix-migrations/` with a manifest and user
configuration. The manifest points to a separate root-only
`/var/root/nix-migration.*` directory containing `system.tar` and resolved
copies of linked settings. The archive preserves the original links. These
records cannot reconstruct a deleted store. If you use nonstandard
`NIX_USER_CONF_FILES`, back those files up separately before migration.

If any step fails, stop and follow
[Migration troubleshooting](#migration-troubleshooting). After success, keep the
backups, open a new terminal and continue with
[Build and activate](#build-and-activate). Use Make for the first switch because
an older shell or Darwin generation may still expose an upstream executable.

## Build and activate

Start here after successful setup or migration. Review the configured account
and sign in to the Mac App Store for Xcode before activation.

### Check and build

```bash
make check-nix
make test-nix
make build
```

Stop on any failure. The build prepares the full system in `result` without
activation. Use `make build-light` or `make build PROFILE=github-runner` for
those profiles and select the same profile at installation. Keep `flake.lock`
unchanged during deployment.

Git-backed flakes exclude untracked files. Add new configuration files to Git
before building; edits to already tracked files need no commit to take effect.

### Activate the selected profile

Use `make install` for the standard desktop, `make install-light` for the
lightweight desktop or `make install PROFILE=github-runner` for a runner.

`make install` first runs `make build` as your user. Both desktop profiles then
[prepare the writable Android SDK](#android-sdk-maintenance) as your user.
Installed SDK components persist even if the switch later fails. After setup
succeeds, Make uses `sudo` to run `darwin-rebuild switch` from the built
`result` system. This works before `darwin-rebuild` is on PATH and records the
system generation for rollbacks. The switch step re-evaluates the locked flake
and normally reuses the completed build. If the build fails, activation does not
run. This is the step that changes the system. Activation configures shell
initialization, installs the persistent package profile, leaves Nixd in charge
of Nix, adopts existing native Homebrew, and installs missing app bundles in
`/Applications`. Existing apps are preserved, including versions installed by
their own updaters. It also activates Home Manager, applies desktop preferences,
and performs the first-time personal settings restoration described below.

Existing Homebrew packages remain installed because `cleanup = "none"`;
automatic Brew updates and upgrades are disabled. Existing applications are left
in place. Missing PKG products are installed automatically with Apple’s
`installer` as root, before app bundles and Home Manager settings restoration.
[nix-homebrew](https://github.com/zhaofengli/nix-homebrew) provides the
existing-installation adoption via `autoMigrate = true`.

PAM authentication files remain managed by macOS
(`security.pam.services.sudo_local.enable = false`), because this laptop
protects `/etc/pam.d`.

On all profiles, activation checks `/etc/nix/nix.custom.conf` after verifying
Determinate. If the file is empty or contains only whitespace and comments, it
moves the original into a unique private backup and prints the path. Active
settings or includes stop activation before Rosetta or Bash setup. See
[Recover from a nix.custom.conf conflict](#recover-from-a-nixcustomconf-conflict).

Activation automatically preserves an unmanaged regular `/etc/bashrc` before
nix-darwin adopts it. The original file is moved atomically into a private,
unique `/etc/bashrc.before-nix-darwin.*/bashrc` backup, whose exact path is
printed during activation. Existing backups and nix-darwin-managed links are
left intact. Backup failures stop activation; unrelated symlinks and non-regular
files require manual inspection. This runs for both desktop profiles, only
during activation.

Custom content from the old Bash configuration remains in the backup rather than
being sourced automatically. Move any custom setup you want to retain into
`/etc/bash.local`, which nix-darwin's Bash configuration sources.

For other conflicting `/etc` files, inspect and preserve the specifically named
file, then follow the error message and rerun the same command. Do not delete
`/etc/nix` or Homebrew to work around a conflict. If macOS requests App
Management permission for your terminal, allow it so activation can install the
app copies.

### Recover from a nix.custom.conf conflict

The
[Determinate installer](https://github.com/DeterminateSystems/nix-installer/blob/main/src/action/common/place_nix_configuration.rs)
can create `/etc/nix/nix.custom.conf` before the
[Determinate Darwin module](https://docs.determinate.systems/guides/nix-darwin/)
starts managing it.
[nix-darwin checks existing files](https://github.com/nix-darwin/nix-darwin/blob/c3e90c89649b07d1a96e4b9dd6cd0d6e44b91a74/modules/system/etc.nix#L39-L87)
before linking the new configuration. A failure here can occur after a
successful build. Leave `/etc/nix/nix.conf` and any Bash backup alone.

If an older checkout reported this conflict, retry with the updated checkout
first. An empty or comment-only regular file needs no manual intervention. If
activation reports settings, inspect the file privately on the target Mac.

```sh
sudo ls -ld /etc/nix /etc/nix/nix.custom.conf
```

Stop if either path is a symlink or the file is not regular. Otherwise, inspect
the file with `sudo cat /etc/nix/nix.custom.conf` and review any includes. Port
required non-secret settings to `determinateNix.customSettings` in
`darwin-host.nix` and arrange separate storage for secrets. Keep credentials out
of Git, the Nix store and shared logs. Moving the file will deactivate its
settings until replaced.

Only after reviewing the file and accounting for its settings, preserve the
original in a new root-only directory on the same filesystem. Run this once.

```sh
sudo /bin/sh -eu -c '
  file=/etc/nix/nix.custom.conf
  test ! -L /etc/nix
  test ! -L "$file"
  test -f "$file"
  backup=$(mktemp -d "$file.before-nix-darwin.XXXXXX")
  mv "$file" "$backup/"
  echo "Preserved $file in $backup"
'
```

Retry the same install command (`make install` for the standard profile). Keep
the backup until you have verified the new configuration.

## Verify the installation

Open a new terminal and return to the repository root.

```bash
make check-nix
type -a nix determinate-nixd darwin-rebuild
nix --version
sudo /nix/var/nix/profiles/default/bin/nix --version
launchctl print system/systems.determinate.nix-daemon
nix registry list
nix flake metadata --no-update-lock-file
```

Both client versions should identify Determinate Nix. Expect a responsive
daemon, the
[Determinate launchd service](https://docs.determinate.systems/troubleshooting/native-linux-builder/),
and no loaded `system/org.nixos.nix-daemon`. The system registry should point
`nixpkgs` to the flake's locked input. This configuration no longer exports a
channel search path. Use flake inputs for projects that relied on that lookup.
Verify again after a second switch and reboot. For a runner, also check
`type -a nix` and `nix --version` inside a scheduled job.

The daemon probe in `make check-nix` sets
[`NIX_REMOTE=daemon`](https://manual.determinate.systems/command-ref/conf-file.html#conf-store)
and reads the system configuration. For this probe only, it ignores
[personal Nix configuration](https://github.com/DeterminateSystems/nix-src/blob/main/src/libstore/globals.cc#L106-L130)
and
[socket overrides](https://manual.determinate.systems/command-ref/env-common.html).
This avoids forwarding a restricted store override. Leave
[`trusted-users`](https://manual.determinate.systems/command-ref/conf-file.html#conf-trusted-users)
unchanged.

### Desktop tools

For either desktop profile, also verify the personal tools.

```sh
type -a git node rg rustup adb sdkmanager brew
git --version
node --version
adb version
sdkmanager --list_installed
printf 'ANDROID_HOME=%s\nJAVA_HOME=%s\n' "$ANDROID_HOME" "$JAVA_HOME"
brew list --versions
brew services list
open '/Applications'
```

Expect `nix` in `/nix/var/nix/profiles/default/bin`. Other packaged commands
such as `rg` and `git` normally resolve through `/run/current-system/sw/bin`. If
a Brew version wins, inspect `.zprofile` and `.zshrc` for later `brew shellenv`
calls, PATH assignments, aliases, or version-manager initialization. Keep Nix's
system profile before duplicate Brew commands when you want the Nix versions to
run.

JDK 21 and JDK 25 are declared in `android.nix`. JDK 21 is the default for
`java`, `javac`, and `JAVA_HOME`; `JAVA_21_HOME` and `JAVA_25_HOME` point to
each installation. After activation, check both with
`"$JAVA_21_HOME/bin/java" -version` and `"$JAVA_25_HOME/bin/java" -version`. To
use JDK 25 in the current shell:

```bash
export JAVA_HOME="$JAVA_25_HOME"
export PATH="$JAVA_HOME/bin:$PATH"
```

Use `JAVA_21_HOME` in the same commands to switch back to JDK 21. Select the
appropriate JDK home explicitly in IDEs that do not inherit shell variables.

Activation registers both complete JDK bundles with macOS through stable links
at `/Library/Java/JavaVirtualMachines/nix-jdk-21.jdk` and
`/Library/Java/JavaVirtualMachines/nix-jdk-25.jdk`. The Java environment
variables above point to their `Contents/Home` directories. This lets Gradle
discover the JDKs through macOS even when Android Studio is launched from
Finder. Activation updates these links when Nix changes a JDK version and
refuses to overwrite an unrelated installation or symlink at either path. Other
JDK installations are preserved; no Gradle project or user settings are
rewritten.

After activation, restart Android Studio and retry Gradle sync. Verify macOS
discovery with `/usr/libexec/java_home -V` and
`/usr/libexec/java_home -v 21 --exec java -version`. Gradle daemon criteria that
request Java 21 can then use the local JDK without a download URL, provided
toolchain auto-detection is enabled. Java 21 remains the configured shell
default; macOS's unversioned `java_home` command may select Java 25.

Kiri preferences in `settings/kiri.json` seed missing build, builder, UI, and VM
settings during activation, including remembered prompts. Existing choices take
precedence except for the embedded terminal’s `termFont` in `~/.kiri/ui.json`,
which activation sets to MesloLGS NF. The interface and log fonts stay
unchanged. The snapshot omits device identity, previous Docker context and
builder state, and the last-seen timestamp.

Kiri uses Forge for native builds. For the Docker CLI, activation links Kiri’s
bundled Buildx and Compose plugins into Docker’s plugin directory when their
entries are missing. The shell enables BuildKit for `docker build`. Check plugin
discovery with `docker buildx version` and `docker compose version`.

GUI apps use their normal `/Applications` locations and remain writable. To
explicitly reinstall pinned versions, use the native installer command:

```bash
mac-config-install-apps --only signal zed --replace-existing
```

Replacement requests quit running apps gracefully and stop if an app remains
open. Each old bundle is archived and verified as a timestamped `.zip.bckp`
under `~/.local/state/nix-macos-config/apps` before replacement. Extended
attributes and internal symlinks are preserved. The backup directory must be on
the same filesystem as `/Applications` because it also holds the original
temporarily for atomic rename recovery. App settings are not deleted. Extract a
backup with
`ditto -x -k '/path/to/Example.app.TIMESTAMP.zip.bckp' '/path/to/recovery'`;
quit the app before restoring the recovered bundle to `/Applications`.

Android projects use Android Studio’s writable SDK at `~/Library/Android/sdk`.
Check IDE/project SDK paths when migrating from the former Nix SDK; see
[Android SDK maintenance](#android-sdk-maintenance).

### Optional cleanup after verification

Follow [Removing previous installations](#removing-previous-installations)
below. There is no required mass-uninstall step. Keep Homebrew itself: this
configuration intentionally manages it for packages that need it.

Activation installs missing NordVPN, Tailscale, Insta360 Studio, 1Password,
RØDECaster, and Google Earth Pro apps using their pinned vendor PKGs. Existing
app bundles are preserved, including self-updated versions. To explicitly update
or repair an existing installation, open its staged installer, for example:

```bash
open /run/current-system/sw/share/macos-pkgs/tailscale.pkg
```

The other staged files are `nordvpn.pkg`, `insta360-studio.pkg`,
`onepassword.pkg`, `rodecaster-app.pkg`, and `google-earth-pro.pkg` in the same
directory. Apple's Installer handles choices and administrator authorization.
See [PKG installation and updates](#pkg-installation-and-updates).

For subsequent changes, see [Normal maintenance](#normal-maintenance).

## Migration troubleshooting

- **Package assessment failed.** Stop. Check networking, the system clock, and
  the
  [published signing identity](https://docs.determinate.systems/guides/mdm/).
  Never bypass Gatekeeper or run a rejected download.
- **Missing or stale client.** Compare `type -a nix` with
  `/nix/var/nix/profiles/default/bin/nix --version`. If the latter is
  Determinate, use Make for the first activation and open a new terminal.
  Inspect project PATH overrides, user profiles and Flox before removing
  anything. If the default profile is missing but a store exists, repair it
  before retrying. Even an empty `/nix` mount point blocks a fresh install.
  Inspect `diskutil list` for an unmounted volume and reboot after a complete
  removal to clear any leftover synthetic mount point.
- **Interrupted install, competing services, or timeout.** Inspect
  `launchctl print system/systems.determinate.nix-daemon`,
  `launchctl print system/org.nixos.nix-daemon`, `diskutil info /nix` and
  `/var/log/install.log`. A missing service returns a nonzero status. Recheck
  with `make check-nix`. If both services are active, or the new `nix.conf`
  still points into the old Darwin generation, stop before switching. Consult
  [Determinate support](https://docs.determinate.systems/troubleshooting/installation-failed-macos/)
  before attempting destructive recovery.
- **Backup or permission failure.** Check free space, administrator access and
  ownership. Keep earlier backups. After fixing the cause, retry migration only
  if the upstream installation is still healthy. Inspect a root archive with
  `sudo tar -tf /var/root/nix-migration.EXAMPLE/system.tar` using the actual
  path from the manifest. Restore individual settings only after comparing them
  with the current files.
- **Unexpected files in /etc.** See
  [Recover from a nix.custom.conf conflict](#recover-from-a-nixcustomconf-conflict).
  Review any other reported file, including `/etc/nix/registry.json`, separately
  and preserve it under a unique private backup name before adoption. Do not
  overwrite an older backup or edit links through `/etc/static`.

## Remove upstream Nix completely and reinstall

**Destructive recovery only.** Deleting the Nix Store volume destroys
generations, installed profiles, store-backed tools and potentially Flox. A
Darwin rollback cannot recover these. Back up the machine, personal Nix data,
shell configuration and any required credentials outside the store. Ensure you
have a working macOS shell and the checkout outside `/nix`. Stop all Nix
workloads and runners.

1. Identify the installer and any shared ownership. Check
   `ls -l /nix/nix-installer /nix/receipt.json`,
   `pkgutil --file-info /usr/local/bin/nix`, and `diskutil info /nix`. **Stop
   for a mixed or Flox-owned installation** until its shared data and uninstall
   procedure have been reviewed. Do not chain uninstallers.
2. Only if nix-darwin is active, remove its management **while Nix still
   works**. Review and run `sudo /run/current-system/sw/bin/darwin-uninstaller`
   interactively. The
   [pinned uninstaller](https://github.com/nix-darwin/nix-darwin/blob/c3e90c89649b07d1a96e4b9dd6cd0d6e44b91a74/pkgs/darwin-uninstaller/default.nix)
   cleans managed files and services and can restore an upstream daemon. Check
   that `/run/current-system` is gone before proceeding.
3. If the matching Determinate installer executable and receipt own this
   installation, use its
   [supported uninstaller](https://docs.determinate.systems/guides/mdm/#uninstallation)
   with `sudo /nix/nix-installer uninstall`, review its prompts, and skip the
   manual upstream steps. For a failed Determinate installation, follow the
   [macOS recovery guide](https://docs.determinate.systems/troubleshooting/installation-failed-macos/)
   instead.
4. For a traditional multi-user installation follow the
   [official macOS uninstall instructions](https://nix.dev/manual/nix/stable/installation/uninstall.html#macos)
   in order. Compare the current Bash and Zsh initialization files with their
   `.backup-before-nix` copies. Restore matching originals or remove only the
   lines sourcing `nix-daemon.sh`. Preserve later edits.
5. Inspect the two upstream plists under `/Library/LaunchDaemons` for
   `org.nixos.nix-daemon` and `org.nixos.darwin-store`. For each confirmed
   upstream service, use `sudo launchctl unload` with the full plist path, then
   remove that plist as described in the manual. Check
   `dscl . -list /Users | grep '^_nixbld'` and `dscl . -read /Groups/nixbld`
   before removing only verified Nix build accounts and their group.
6. Use `sudo vifs` to remove only the Nix mount entry. Remove only the `nix`
   line in `/etc/synthetic.conf`. Review the manual's root and user profile,
   cache and configuration paths before deleting Nix-owned data. Preserve
   `~/.local/state/nix-macos-config` and the migration backups.
7. Check `diskutil info /nix` and `diskutil list` again. Only after matching the
   intended APFS Nix Store volume and confirming data loss is acceptable, run
   `sudo diskutil apfs deleteVolume /nix` for that mounted volume. Never guess a
   disk identifier. An empty synthetic mount point may remain until reboot.
8. Reboot, open a new terminal, verify with `type -a nix` and `diskutil list`
   that the old installation is gone, then follow
   [Bootstrap prerequisites](#bootstrap-prerequisites). Investigate residual
   links or services if setup detects an incomplete installation.

## Complete inventory mapping

| Original entry           | Managed installation                               |
| ------------------------ | -------------------------------------------------- |
| bison                    | `pkgs.bison`                                       |
| blaze                    | Official prebuilt Apple Silicon release            |
| bun                      | Homebrew formula `oven-sh/bun/bun`                 |
| cmake                    | Homebrew formula `cmake`                           |
| coreutils                | Use macOS's built-in utilities                     |
| ffmpeg                   | `pkgs.ffmpeg`                                      |
| flex                     | `pkgs.flex`                                        |
| gh                       | Homebrew formula `gh`                              |
| git                      | `pkgs.git`                                         |
| git-lfs                  | `pkgs.git-lfs`                                     |
| make                     | `pkgs.gnumake`                                     |
| gradle                   | `pkgs.gradle`                                      |
| htop                     | `pkgs.htop`                                        |
| iperf3                   | `pkgs.iperf3`                                      |
| jq                       | `pkgs.jq`                                          |
| meson                    | `pkgs.meson`                                       |
| neovim                   | `pkgs.neovim`                                      |
| ninja                    | `pkgs.ninja`                                       |
| nixfmt                   | `pkgs.nixfmt`                                      |
| node                     | Homebrew formula `node` (includes npm)             |
| prek                     | Homebrew formula `prek`                            |
| python3                  | `pkgs.python3`; Zsh aliases `python` to `python3`  |
| ripgrep                  | `pkgs.ripgrep`                                     |
| rustup                   | `pkgs.rustup`                                      |
| shellcheck               | `pkgs.shellcheck`                                  |
| trash                    | `pkgs.darwin.trash` (same upstream implementation) |
| tree                     | `pkgs.tree`                                        |
| uv                       | Homebrew formula `uv`                              |
| watch                    | `pkgs.watch`                                       |
| android-commandlinetools | Android Studio SDK Manager                         |
| android-platform-tools   | Android Studio SDK; Homebrew cask as fallback      |
| hiddenbar                | Homebrew cask `hiddenbar`                          |

Android Studio manages SDK components in `~/Library/Android/sdk`.

The full `mac` profile includes the
[Blaze Rust build tool](https://github.com/indexable-inc/blaze) from its
official Apple Silicon release archive. Nix downloads and verifies the archive
pinned in [pkgs/blaze.nix](pkgs/blaze.nix). Home Manager adds the bundled
toolchain records to `~/.blaze/toolchain/` during activation. To verify a
package update independently, run `nix run .#blaze -- --version`.

Playwright **1.61.1** browser dependencies are declared in `home.nix` using
upstream Apple Silicon archives. Home Manager links them under
`~/Library/Caches/ms-playwright`, where the project's Playwright already looks:

- WebKit revision **2311** (macOS 15+): `webkit-2311`.
- Chromium headless shell revision **1228**, version **149.0.7827.55**:
  `chromium_headless_shell-1228`.

Other cached browser revisions remain independent; no global browser-path
override is set. These declarations supply WebKit and headless Chromium, not
headed Chromium or Firefox, and do not replace the project's Playwright package.
When a project requires new revisions, update the declarations to match them.

Both browser hashes were recorded from the builds' reported fixed-output hash
mismatches. Future revision changes follow the same placeholder-and-mismatch
workflow. Recording the hashes does not establish activation or browser runtime
verification.

## One-time user setup

If Git LFS is not already configured:

```bash
# From a repository that needs LFS:
git lfs install --local
```

If Rustup has no default toolchain yet:

```bash
rustup default stable
```

Existing Rustup toolchains stay under `~/.rustup`. Nix pins Rustup itself, not
those downloaded toolchains. Update them using `rustup update`, or let project
`rust-toolchain.toml` files select them. Do not run `rustup self update` against
the Nix installation. A fully Nix-declared compiler can be added later in a
project flake or through a Rust toolchain overlay.

Home Manager owns global Git configuration and the generated shell settings;
make persistent configuration changes in `home.nix` and `settings/git.json`, or
use `~/.zshrc.local` for extra shell customizations. `~/.zshrc` is a writable
entry point that loads `~/.config/zsh/nix-zshrc`; applications can append setup
lines to it. Rebuilds update the generated file and preserve those additions.
Use repository-local Git settings for LFS filters and project overrides. GitHub
credentials and Neovim settings remain user-managed. Open
`/Applications/Hidden Bar.app` and configure launch at login in the application
if desired.

## Personal environment restoration

Everything under `settings/agent-skills/` is copied to `~/.agents/skills/` when
you run `make install`, overwriting the installed copies. No Nix configuration
changes are needed.

[settings/capture.json](settings/capture.json) records the original settings
capture. Home Manager shares the flake's nixpkgs input. Keep
`home.stateVersion = "26.05"` when updating packages.

Home Manager manages Zsh, Oh My Zsh's Git plugin, Powerlevel10k, and the current
prompt configuration. MesloLGS NF is installed for the prompt and Terminal.
`code` and `vscode` launch VS Code; `zed` launches Zed. Login shells use
nix-darwin's default tool order; subshells preserve inherited project
toolchains. Existing Cargo initialization and the Python 3.12 framework path are
retained conditionally. Nix provides the default Python interpreter, and Zsh
aliases `python` to `python3`. No old Flutter or Android/Java environment is
restored. `~/.cargo/bin` is also included when `~/.cargo/env` is absent or does
not update PATH, so Cargo-installed tools are available in interactive and
noninteractive Zsh shells. Inherited project tools retain priority, and
duplicate paths are removed.

The captured global Git settings include Jonathan Dekhtiar's name/email, an
empty signing key, disabled commit signing, disabled forced annotated-tag
signing, and disabled ignored-file advice. Review the identity before adapting
this configuration to another account.

Existing managed dotfiles are backed up with `.before-nix` on adoption. If a
backup already exists, Home Manager stops instead of replacing it; move that
backup aside before retrying. Home Manager's generated Git and shell files are
managed by Nix, while `.zshrc` and editor settings stay writable. When migrating
the old Home Manager `.zshrc` symlink, its contents are backed up privately
under `~/.local/state/nix-macos-config/backups` before replacing it with the
writable entry point. Existing regular `.zshrc` files retain their content after
the new source line; unrelated symlinks require manual review. The shell
migration runs before Home Manager removes obsolete links, respects dry runs,
and preserves the writable file on subsequent activations. Rolling back to a
configuration that manages `.zshrc` directly may require resolving a Home
Manager backup conflict; preserve application additions before doing so.

### Preferences and first activation

Every rebuild applies Dark appearance, `en-US`/`en_US`, automatic capitalization
and period substitution, and captured trackpad preferences (including speed
`0.875`, tap-to-click, tap-to-drag, gestures, and click thresholds). Dock
preferences are autohide enabled, delay `0.0`, animation modifier `0.25`, bottom
placement, size 64, and no recent applications. The bottom-right Hot Corner is
disabled to prevent the Quick Note pop-up.

Finder defaults to List view for folders without a saved view. Every activation
also maintains automatic sorting by name for Desktop icons and the default
Finder Icon view, including with `all --once`. These values live in
`settings/desktop.json`. Icon size, spacing, backgrounds, and unrelated view
preferences are preserved; changed Finder preferences are backed up privately
before writing. Finder is not restarted automatically: relaunch it or log out
and back in to load the preferences. Existing folders can retain Icon view in
their saved `.DS_Store` metadata even when the global default is already List.
In an affected folder, press Command-2 to select List, then Command-J for View
Options. Select "Always open in List view" and, if wanted, "Browse in List view"
for its subfolders. Subfolders with their own saved views may need the same
adjustment. "Use as Defaults" applies view options to folders using that view;
it does not reset every folder's view. Activation does not delete `.DS_Store`
files or overwrite saved folder views.

Homebrew installs Ghostty. Home Manager sets `TERMINAL` for tools that honor it
and selects Ghostty as the Launch Services shell for Unix executables. This
leaves script editor associations and app-specific terminal choices alone. On
first use, approve the change if macOS prompts you.

On the first Home Manager activation, after applications are installed:

- Missing VS Code/Zed settings files are seeded. Existing files and symlinks,
  including dangling symlinks, are preserved.
- The saved 34-entry Dock order (Ghostty last) is restored. Managed apps resolve
  to `/Applications`, with existing original locations as fallback. Missing apps
  are reported and skipped; folder stacks and other preferences are preserved.
  Apps in the Dock snapshot are not implicitly installed.
- The 13 captured Terminal profiles are merged with existing profiles. **Basic**
  is selected for default/startup windows, with its MesloLGS NF 11-point font
  and captured key mappings. Shell selection and Secure Keyboard Entry
  preferences are restored. Existing sessions stay open; reopen Terminal to
  reload its preferences. **Clear Dark** also uses MesloLGS NF, at 12 points, so
  Powerlevel10k icons render in windows using that profile.

Powerlevel10k shows the branch and Git/provider icons using the installed
MesloLGS NF font. Both icons are configured in `settings/p10k.zsh`; setting
`POWERLEVEL9K_VCS_BRANCH_ICON` or `POWERLEVEL9K_VCS_VISUAL_IDENTIFIER_EXPANSION`
to an empty value hides the corresponding icon. Activation maintains the
terminal font in Apple Terminal, VS Code, VSCodium, Zed, Android Studio, Kiri
and existing GitKraken profiles.

Android Studio uses the current installation's `dataDirectoryName` from
`product-info.json`. Activation maintains only `TerminalFontOptions` →
`FONT_FAMILY` in that version's `options/terminal-font.xml`. To preserve
first-launch settings import, activation waits for the IDE to create its
`options` folder and skips versions with a pending `migrate.config`. After
initial setup, the next activation or `mac-config-restore android-studio-fonts`
applies the font.

Xcode's debugger and executable consoles use the selected light and dark color
themes. Activation copies built-in themes into
`~/Library/Developer/Xcode/UserData/FontAndColorThemes` and selects those
copies. If a previous copy has been customized, activation preserves it and uses
a numbered copy for the newly selected built-in theme. For selected user themes
it backs up the originals before updating them. Only console fonts change.
Source fonts, colors and sizes are preserved. A shell opened in Apple Terminal
uses the Terminal profile instead.

GitKraken uses `cli.fontFamily` in `~/.gitkraken/profiles/*/profile`; the repair
preserves its editor font, terminal size, and all other profile fields. The
value includes literal double quotes around the family name (`"MesloLGS NF"`,
represented as `"\"MesloLGS NF\""` in JSON), matching GitKraken's font selector.
An unquoted value is rejected by GitKraken 12.6 at startup and reset to its
default font. Activation applies the font even while GitKraken is running,
without a process check or background agent. GitKraken can still overwrite the
setting when it saves its in-memory profile. If this happens, quit GitKraken,
run `mac-config-restore gitkraken-fonts` from Apple Terminal and reopen
GitKraken. Original profile bytes are backed up privately before an atomic
write; missing profiles are not created, and symlinks and malformed profiles are
refused. There is no macOS setting that forces a font in every application:
other terminals still need an application-specific setting. Workspace or remote
settings can also override an editor's user defaults.

Dock and Terminal each have their own completion marker under
`~/.local/state/nix-macos-config`. Subsequent activations preserve changes to
Dock order and Terminal profiles except for managed fonts and key bindings.
Every activation sets Shift+Return and Shift+keypad Enter in all Terminal
profiles to send `ESC [13;2u` (Shift+Enter), allowing Codex CLI to insert a line
break while plain Enter still submits. This also repairs existing laptops and
profiles created after the initial deployment. Other key bindings and profile
settings are preserved. After a binding repair, fully quit and reopen Terminal
to load it. Failed operations remain eligible for retry. Missing Dock apps do
not block restoration; explicitly rerun it after installing them. Preference
backups are binary plists in the private `backups/` directory under that state
directory. Explicit editor restores also back up replaced files.

Apple Terminal maintains Option+Left/Right for word navigation. Use Ctrl+A and
Ctrl+E to move to the beginning and end of the command line. The repair removes
the old Command+Left/Right mappings (`@F702` and `@F703`) only when their values
match the ones this configuration installed. Those entries can crash Terminal on
launch with `NSUnknownKeyException`. If affected, run the updated
`mac-config-restore terminal --once` from another terminal, then reopen Apple
Terminal. Older versions of the command reintroduce the crash.

Activation sets MesloLGS NF in every supported profile while keeping its font
size, colors and other settings. Profiles without a font inherit the captured
Basic font. An unreadable font archive is preserved and reported while the
remaining profiles and key bindings are repaired. These repairs run even with
`terminal --once` and preserve your default profile. Fully quit and reopen
Terminal to reload saved preferences.

VS Code, VSCodium and Zed receive terminal-only Shift+Enter bindings on every
activation, sending the same `ESC [13;2u` sequence. The repair covers the
default and existing named profiles of both VS Code and VSCodium. It can create
VSCodium's keybindings file before first launch when the app is installed. It
preserves other shortcuts and backs up changed files. A malformed file or
symlink is left untouched and reported after the other profiles and editors have
been processed. JSONC/JSON5 comments remain in the backups. Modified files
become JSON.

**In GitKraken and Kiri, use Ctrl+J for a newline in Codex.** The managed
Shift+Enter bindings above do not apply to either app. Their embedded terminals
can send the same carriage return for Enter and Shift+Enter. Codex cannot
distinguish those keystrokes, and Zsh bindings do not control Codex's input.
GitKraken's
[terminal preferences](https://help.gitkraken.com/gitkraken-desktop/terminal/)
cover appearance and autocomplete but offer no custom terminal key sequence.
Option+Return is another newline shortcut when the terminal sends `ESC` followed
by a carriage return. In Android Studio, look for **Send Esc+CR on Shift+Enter**
under Advanced Settings. For longer prompts,
[Codex also supports Ctrl+G to open an external editor](https://learn.chatgpt.com/docs/cli-customization).
There is no native macOS switch that makes Shift+Enter distinct in every
embedded terminal. The configuration keeps native app behavior rather than
installing a global keyboard remapper. Fonts and keybindings are managed here
for supported apps so their settings do not need repeated manual repairs;
additional terminal apps still need an adapter for their own settings.

After activation, these commands run as your user (never with `sudo`):

```sh
mac-config-restore all --dry-run
mac-config-restore finder                  # Maintain Desktop/Finder icon sorting
mac-config-restore dock
mac-config-restore terminal
mac-config-restore editors                 # Seed only missing files
mac-config-restore editor-fonts            # Repair VS Code/VSCodium/Zed terminal fonts
mac-config-restore android-studio-fonts    # Repair the installed version’s terminal font
mac-config-restore xcode-fonts             # Repair console fonts in the selected themes
mac-config-restore gitkraken-fonts         # Optional: repair all existing profiles immediately
mac-config-restore editor-keybindings      # Repair terminal Shift+Enter in VS Code/VSCodium/Zed
mac-config-restore editors --replace-existing  # Back up and replace editor files
```

The underlying `scripts/restore_settings.py` also supports `--source`, `--home`,
and `--once`; Home Manager invokes `all --once` and respects activation dry
runs. Restore commands deliberately reapply captured preferences unless `--once`
is specified. Nix rollback does not undo writable preferences; retain the
backups.

### Editors and extensions

VS Code and Zed keep their captured preferences in writable user files.
`settings/code-settings.json` sets `terminal.integrated.fontFamily` to
`'MesloLGS NF'`; `settings/zed-settings.json` sets `terminal.font_family` to
`MesloLGS NF`. Activation maintains these keys in existing settings as well as
new installations. The full profile installs both VS Code and VSCodium. VSCodium
receives only the terminal font and sharing keys in its own
`Library/Application Support/VSCodium/User/settings.json`, creating that file
when VSCodium is installed. Both distributions share the font key through
`workbench.settings.applyToAllProfiles`, retaining existing entries. Other
settings, including terminal sizes and editor/UI fonts, are preserved. The font
repair skips missing VS Code and Zed files, refuses symlinks, and backs up
original bytes privately before an atomic write. Changed JSONC/JSON5 files are
serialized as JSON, so comments and formatting remain in the backup. Unchanged
files are not rewritten. If one editor fails, repair continues for the other
editors and the command returns a failure status. Reload the editor if an open
terminal retains its previous font. There were no captured user shortcut,
snippet, task, or additional profile files; the terminal Shift+Enter bindings
above are maintained separately. The Flutter SDK path, explicit Python
interpreter path, temporary Postman instruction files, and version-specific
Continue extension schema reference were omitted as requested. The
`.github/instructions` setting is retained.

The inventory records 37 VS Code extensions and nine Zed extensions: Dockerfile,
Git Firefly, HTML, Log, Make, Nix, reStructuredText, Ruby, and TOML. Observed
versions are an audit snapshot, not marketplace pins. Existing extensions are
not downgraded or removed.

```sh
mac-config-setup-editors all
# Open Zed so it can download the requested extensions, then:
mac-config-setup-editors all --verify
```

`code` and `zed` can replace `all` to select one editor. VS Code installs
missing IDs through its native app CLI and reports failures. Zed uses
`auto_install_extensions` on launch. The explicit Zed setup command backs up and
merges that key into existing JSON/JSONC settings, preserving other values;
comments are normalized when a merge is needed. It refuses to write through
symlinks. Verification exits nonzero while any requested extension is missing.
Routine activation never runs marketplace installation commands.

### Native applications and updates

`mac-apps.nix` pins vendor downloads by SHA-256, including Chrome, Firefox,
Brave, Raycast, Android Studio, Docker Desktop, Google Earth Pro, and RØDECaster
App. Chrome, Brave, Docker, and RØDECaster use mutable vendor endpoints:
changing their URL/hash is an explicit bootstrap update, independent of
`flake.lock`. The archive filename is not assumed to be the installed app's
version.

DMG/ZIP app bundles live directly in `/Applications`, owned by the installing
user and writable so their built-in updaters can run. Vendor PKGs determine
their own ownership and update behavior. Ordinary rebuilds install only missing
DMG/ZIP apps and never downgrade self-updated copies. `mac-config-install-apps`
mounts DMGs read-only with
[`diskutil image attach`](https://keith.github.io/xcode-man-pages/diskutil.8.html),
copies bundles with `ditto` to preserve extended attributes and vendor
signatures, and runs `diskutil eject` on the temporary mount point. Zed's seeded
settings enable its automatic updates. Existing editor settings remain preserved
unless explicitly restored or edited.

Browser profiles, logins, extensions, Docker data, and Android SDKs remain
user-managed. Raycast settings and plugins are configured by hand; no Raycast
export is captured in the repository. Local migration backups may contain app
profiles and must remain private.

Hidden Bar stays a Homebrew cask. Codex CLI and Claude Code use the `codex` and
`claude-code` casks; Railway CLI and herdr use the `railway` and `herdr`
formulae. These are separate from the Codex and Claude desktop apps. Claude's
package-manager auto-update is enabled with
`CLAUDE_CODE_PACKAGE_MANAGER_AUTO_UPDATE=1`. Homebrew’s shell initialization is
disabled so it cannot put legacy Brew tools ahead of Nix; Brew-only CLIs remain
available later in PATH. Other Homebrew updates are explicit:

```sh
brew upgrade --cask codex
brew upgrade railway
```

Existing credentials are retained. Avoid installing duplicate npm copies of
these CLIs.

Bun, CMake, GitHub CLI, Node (including npm), prek, and uv are also installed
through Homebrew so they can be upgraded independently of the Nix lockfile. Bun
uses the official `oven-sh/bun` tap. After activating this configuration with
`make install`, open a new login shell and check which installations are
selected:

```sh
type -a bun cmake gh node npm prek uv
brew upgrade bun cmake gh node prek uv
```

After activation, verify `bun --version` is **1.4.2 or newer**. There is no
automatic minimum-version check. If Brew installs an older version from a stale
tap, refresh its catalog with `brew update`, then run
`brew upgrade oven-sh/bun/bun`.

These commands should resolve to `/opt/homebrew/bin` outside project-specific
environments. An existing standalone installation, such as `~/.local/bin/uv`,
may take precedence; inspect it before choosing whether to remove it. Activation
does not remove standalone installations or change existing npm prefix settings.

Use `brew upgrade bun` instead of `bun upgrade`, as recommended by
[Bun's upgrade guide](https://bun.com/guides/util/upgrade).
[uv disables self-updates for package-manager installations](https://docs.astral.sh/uv/getting-started/installation/#upgrading-uv),
so use `brew upgrade uv` instead of `uv self update`. Use `brew upgrade node` to
update Node and its bundled npm together. Routine Nix activation preserves
installed Brew versions; Brew upgrades remain explicit.

`debloat` is installed from the upstream `oleksandrkrupko/debloat` tap. Every
`make install` applies `debloat --preset balanced` after Homebrew and user
setup, as the configured user. It may request that user's sudo password. The
preset disables telemetry, Siri/Apple Intelligence, iMessage/Continuity, and
Family services; see the
[upstream preset documentation](https://github.com/OleksandrKrupko/mac-os-debloat#presets).
It does not disable SIP. Command failures stop activation. Builds and tests do
not execute debloat against the host.

### Xcode and Apple developer tools

Before the first activation, sign in to the Mac App Store as the account in
`host.nix`. On all three profiles, `make install` installs Xcode from the App
Store, selects `/Applications/Xcode.app/Contents/Developer`, accepts the license
and runs any pending first-launch tasks. A subsequent activation repeats these
checks after an Xcode update. To verify the installation on any profile, run
`xcodebuild -checkFirstLaunchStatus` and `xcrun --sdk macosx --show-sdk-path`.

The desktop profiles also provide the development-tools verifier.

```sh
mac-config-verify-development-tools
# Before activation, using an existing Python:
python3 scripts/verify_development_tools.py
```

This read-only check verifies full Xcode selection, its version and first-launch
readiness, the Command Line Tools receipt and files, clang, and macOS SDK
resolution. It returns nonzero with diagnostics for missing/incomplete tools; it
never installs tools, changes `xcode-select`, or accepts licenses.

### Settings validation

```sh
make test
```

`make test` requires uv and uses `uv run --with json5==0.13.0` to supply its
Python dependency and run unittest. Linux CI installs uv with
`astral-sh/setup-uv` and calls the same `make test` target. The separate Linux
lockfile job uses
[the Nix action's default flake support](https://github.com/cachix/install-nix-action/blob/v32/install-nix.sh#L32-L33).

For the complete Apple Silicon Nix check, including generated Home Manager Zsh
files, run `make test-nix`. This uses Nix's packaged Python/json5 inside the
builder. Both targets use temporary test data; neither builds vendor apps,
activates the system, or updates the lockfile. The uv run skips tests requiring
generated Zsh files, activation scripts, app build phases and the packaged
monitor. Platform-specific tests also skip on unsupported hosts.

The Nix check replays synthetic Determinate logs through the patched monitor
with a fake Nix client. It checks cache transfers, concurrent progress rows in a
pseudo-terminal, hash mismatch diagnostics and failure exit codes.

Bootstrap tests use fake installers, signatures, services, and temporary
backups. They check the upstream daemon before migration and the Determinate
daemon after installation. Make tests verify the client commands and block
deployment when a check or build fails. The Nix settings check covers daemon
ownership, the registry pin, the activation guard and default profile PATH
precedence across all three profiles.

The settings tests use temporary homes and mocked preferences. They cover repeat
activation, existing files/symlinks, backups, failure retries, Dock path
resolution, binary Terminal profiles, extension setup failures, and developer
tool diagnostics. The portable tests run in CI and are supplemented on macOS by
a native archive round-trip test, covering extended attributes, permissions, and
symlinks. App installer tests also cover preserved self-updates, concurrent
installation, backup failures, failed replacement, attribute failures, and
mounted-image cleanup. Runtime GUI verification is performed after activation:
open a new shell, check aliases and Git values, launch the editors/browsers,
verify extensions, and check Dock/Terminal behavior.

## Android SDK maintenance

Android Studio manages the writable SDK at `~/Library/Android/sdk`.
`android.nix` points `ANDROID_HOME` and `ANDROID_SDK_ROOT` there, using the
configured account’s home directory. It also adds the SDK’s `platform-tools` and
`cmdline-tools/latest/bin` directories ahead of the Homebrew fallback paths. Nix
provides JDK 21 and JDK 25, with JDK 21 as the default.

Run `make install` or `make install-light` without sudo as the account in
[`host.nix`](host.nix). Both prepare Android SDK Command-line Tools (latest),
Android Platform 36 and Build Tools 36.0.0 for Quest APK signing tests. Both
desktop builds include a bootstrap SDK Manager pinned by nixpkgs. Setup uses it
only when the writable SDK lacks `cmdline-tools/latest/bin/sdkmanager`.
Otherwise it uses the SDK's own manager to request missing components. A
complete installation skips SDK Manager entirely.

Review any Google license prompt in the terminal. If you decline or a download
fails, the system switch stops. Rerun the install command to resume. If SDK
Manager reports a package as installed but setup still reports missing files,
repair that package in Android Studio's SDK Manager. You can rerun SDK setup
from this checkout without activating the system.

```sh
nix run --no-update-lock-file .#android-quest-tools
```

For native Quest builds, also install NDK `28.2.13676358` through Android
Studio.

After `make install`, open a new login terminal and check:

```sh
printf 'ANDROID_HOME=%s\nANDROID_SDK_ROOT=%s\n' "$ANDROID_HOME" "$ANDROID_SDK_ROOT"
type -a adb fastboot sdkmanager
"$ANDROID_HOME/build-tools/36.0.0/aapt2" version
"$ANDROID_HOME/build-tools/36.0.0/apksigner" version
ls "$ANDROID_HOME/platforms/android-36/android.jar"
```

For Finder-launched Android Studio, explicitly select the same SDK directory;
shell environment variables do not configure every GUI process. Update any
project `local.properties` file whose `sdk.dir` still points into `/nix/store`.
The declared Homebrew `android-platform-tools` cask remains available as a
fallback when the Studio SDK’s platform tools are absent.

## Downloaded macOS applications

`mac-apps.nix` is the shared inventory for all downloaded applications.
`app-installation.nix` consumes its automatic entries during system
configuration, and all packages are exposed as flake outputs. Entries with
`manualInstall = true` are excluded from normal system builds and activation.
The host targets Apple Silicon. Google Earth Pro is an explicitly allowed Intel
application and requires Rosetta 2 as do some vendor SDK installers. Before
other activation steps, `configuration.nix` checks Intel execution with
`/usr/bin/arch -x86_64 /usr/bin/true`. If unavailable, activation runs
`/usr/sbin/softwareupdate --install-rosetta --agree-to-license` as root and
verifies Intel execution again. This automatically accepts Apple's Rosetta
license and may download Rosetta from Apple. A failed installation or failed
verification stops activation and remains eligible for retry; working Rosetta
installations are left alone. Evaluation and `make build` do not install it.
This does not enable Intel Homebrew or change the ARM64 build target.

| Format          | Build behavior                                | Activation behavior                      |
| --------------- | --------------------------------------------- | ---------------------------------------- |
| `dmg` (default) | Extract HFS/APFS image, copy the named `.app` | Install in `/Applications`               |
| `zip`           | Extract ZIP, copy the named `.app`            | Install in `/Applications`               |
| `pkg`           | Stage the complete, unmodified installer      | Install missing app with Apple installer |
| `zip-pkg`       | Extract ZIP and require exactly one PKG       | Install missing app with Apple installer |
| `dmg-pkg`       | Extract DMG and require exactly one PKG       | Install missing app with Apple installer |

Every download uses `fetchurl` and a fixed SHA-256 hash. Building prepares files
in the Nix store; it never runs a vendor installer, launches an app, or changes
`/Applications`. Only unpack and install phases run, preserving original
binaries and resources without patching or re-signing. Signatures stored in
extended attributes require the native activation copy described below for VLC;
the Nix store cannot preserve those attributes.

Add an entry to `mac-apps.nix`; no additional module edits are needed. Use an
Apple Silicon or universal macOS download where available. The host remains
Apple Silicon even for explicitly permitted Intel apps:

```nix
example = {
  url = "https://example.com/Example-1.2.3.dmg";
  hash = lib.fakeHash;
  # format = "zip";  # Default: "dmg"; also "pkg", "zip-pkg", or "dmg-pkg".
  # appName = "Example.app";  # Optional bundle name override; required for PKGs.
  # downloadName = "custom.dmg";  # Optional; default: entry name + archive extension.
};
```

DMG/ZIP entries automatically discover the single `.app` bundle and keep its
name in `/Applications`, including when it is inside a wrapper directory.
Discovery skips bundled helper apps, hidden directories, `__MACOSX`, and
symlinks. Zero or multiple apps cause an error. `appName` optionally overrides
the destination name. Existing apps remain untouched unless replacement is
explicitly requested. The first activation discovers each unnamed bundle and
caches its name in `~/.local/state/nix-macos-config/app-bundles.json`. Later
activations skip existing apps before mounting or unpacking their archives. A
changed source or format, a missing app, or an unreadable cache triggers fresh
discovery. Explicit replacement always opens the archive. The cache is updated
atomically only after successful installation or adoption of an existing app.

DMG builds detect the image's filesystem and use `undmg` for HFS or `7zz` for
APFS. No per-app extractor setting is needed. Unrecognized or ambiguous image
layouts fail with an error; extraction failures are propagated. Native
installation still mounts the original DMG read-only and copies with `ditto`.

There is no `version` field: the supplied URL and hash select the download. Its
store filename defaults to `<entry-name>.<archive-extension>`, even for URLs
without a filename. `downloadName` is only an optional filename override.
Changing this filename can cause Nix to fetch the source again.

Automatic PKGs are staged during the build and run as root during activation
when the expected app is missing. They require `appName` to check for an
existing installation and verify the result. Optional entries with
`manualInstall = true` only stage an installer for explicit installation and may
omit `appName`. Archives containing multiple PKGs are rejected instead of
selecting an arbitrary installer.

To add or update an app, preserve the exact supplied URL, including generic
`latest` endpoints, and set `hash = lib.fakeHash;`. Configuration-only edits
leave that placeholder pending; do not prefetch installers or start downloads
just to discover hashes. When your normal rebuild reports a hash mismatch, copy
the exact `got: sha256-...` value into that app's `hash` without changing its
URL. If explicitly building the app, use this sequence:

```bash
# Stage newly added files first when using a Git-backed flake.
nix build .#example.src --no-link
# Replace the fake hash with Nix's reported hash, then:
nix build .#example --no-link
sudo darwin-rebuild switch --flake .#mac
```

For the existing inventory, substitute an attribute such as `signal`, `ariane`,
`onepassword`, or `insta360-studio`. App URLs/hashes are independent of
`flake.lock`; `nix flake update` alone does not update them. A mutable `latest`
URL is still pinned by its hash, but a fresh download will fail if the vendor
replaces the file. Keep the supplied URL and resolve that mismatch explicitly;
do not replace generic endpoints with version-specific redirect targets. See
[AGENTS.md](AGENTS.md) for the repository workflow.

### Optional Brother ICA scanner driver

`brother-scanner` stages the PKG inside the supplied
[Brother ICA scanner driver DMG](https://download.brother.com/welcome/dlf106898/Brother_ScannerDrivers_ICA_1_16_0.dmg).
The supplied filename identifies this as an ICA scanner driver. It is optional:
`make build`, `make install`, and `mac-config-install-pkgs` do not download or
install it. Keep `manualInstall = true`; the automatic PKG installer expects an
application in `/Applications`.

From the repository root, build and extract the installer without activating the
system:

```sh
nix build --no-update-lock-file --out-link result-brother-scanner .#brother-scanner
```

When ready to install the driver, run Apple's installer explicitly:

```sh
sudo /usr/sbin/installer -pkg ./result-brother-scanner/share/macos-pkgs/brother-scanner.pkg -target /
```

This command runs the vendor PKG as root and can modify files outside
`/Applications`. Repeating it reruns the installer; there is no automatic
installed-driver check. Nix rollback does not uninstall the driver. Follow any
restart instructions from the installer, then test scanning with your device.
The download hash, archive layout, macOS/device compatibility, and scanning have
not yet been verified for this entry.

### Download progress

Run `make build` or bare `make` from the repository root. Make checks
Determinate Nix and runs
[nix-output-monitor](https://github.com/maralorn/nix-output-monitor) from the
locked flake. The [Makefile](Makefile) invokes the default profile client
directly, so this works before the first activation. Only `make lock` requests
input updates.

All profiles use the same [patched monitor](pkgs/nix-output-monitor.nix).
Determinate adds
[named activities and metadata results](https://github.com/DeterminateSystems/nix-src/blob/main/src/libutil/include/nix/util/logging.hh)
(`10113` and `10114`) that the
[2.2.0 parser](https://github.com/maralorn/nix-output-monitor/blob/v2.2.0/nix-output-monitor/lib/NOM/Parser/JSON.hs)
rejects. The patch accepts those events without dumping HTTP and provenance
payloads. Inbound cache transfers update the live download summary without
printing each store path. Warnings, build logs, unexpected parser errors and
hash mismatches still appear.

The first `make test-nix` or `make build` may download a large Haskell toolchain
and compile the patched monitor. Nix manages those dependencies and reuses the
result while it remains in the store. This preparation uses Nix's own display.
Activation and native installers also use their own output. An already running
monitor keeps its original behavior until the next build.

The build uses `--keep-going` so a hash mismatch or other build failure does not
cancel independent downloads and builds. Successful outputs remain available in
the Nix store for the next attempt, unless garbage-collected. The command still
exits with a failure status, and `make install` does not activate until the
build succeeds. Correct each mismatched hash using its reported `got:` value,
then rerun `make build`. This does not provide download resumption after
cancellation or automatically accept mismatched hashes.

The download builder converts curl's meter into structured Nix phase updates
such as `download 42.0%`. The monitor displays these beside each active build,
with updates limited to twice per second per download. It does not flood the log
with progress-bar lines. Percentages require a known transfer size; otherwise
the status says `downloading (size unknown)`. Ordinary curl errors are
preserved, as are stdout, exit status, fetchurl retries, and Nix hash
verification. A 100% transfer is not proof of successful hash verification.

To diagnose a monitor problem, build the standard desktop with the native
single-row display. This preserves the lockfile and creates `result` without
activating anything.

```sh
make check-nix && /nix/var/nix/profiles/default/bin/nix build \
  .#darwinConfigurations.mac.system --no-update-lock-file --keep-going --out-link result
```

After a nixpkgs update, replay the same tests against the unpatched monitor.
Remove compatibility changes as upstream support lands. Keep the concise cache
display and regression tests.

### Cleaning unused Nix store data

Run `make clean-cache` to remove all unreferenced Nix store paths, including
unused downloads and build dependencies. It runs `nix store gc` directly,
without evaluating or building the flake. To preview deletions, run
`nix store gc --dry-run`.

Nix preserves anything referenced by current profiles, retained generations, and
build links such as `result` or `result-*`. This includes rollback closures and
completed builds that have not been activated, so "unused" means unreferenced by
Nix rather than simply absent from the current system. This target preserves
those roots and generations, native apps in `/Applications`, Homebrew data, and
user settings. Collected dependencies may need downloading again for a future
build.

### PKG installation and updates

Building downloads and stages PKGs without running them. During system
activation, `mac-config-install-pkgs` runs
`/usr/sbin/installer -pkg … -target /` as root for each missing app. It
preserves existing app bundles, verifies that each successful installer produced
the expected app, and reports failures with a nonzero exit status. A failed
activation can be retried; apps already installed are skipped. Vendor ownership,
services, and drivers are handled by the installer.

Preview missing PKG installations without making changes:

```sh
mac-config-install-pkgs --dry-run
```

For an explicit update or repair of an existing app, open a prepared installer
in Apple's Installer UI, which handles choices, authorization, and prompts:

```bash
nix build .#nordvpn
open result/share/macos-pkgs/nordvpn.pkg
```

After activation, staged installers are also available under
`/run/current-system/sw/share/macos-pkgs/`. The supplied 1Password ZIP contains
only a downloader, so the inventory uses the vendor's complete PKG. Insta360 and
RØDECaster ZIPs are unpacked to expose their PKGs; RØDECaster requires its
vendor installer for driver components. Google Earth Pro’s Intel DMG contains a
signed PKG, which is installed the same way when its app is missing. HandBrake
and Zed download pages are resolved to their underlying versioned GitHub DMGs.

Keep application rollback copies in ZIP archives ending in `.zip.bckp`, not only
unpacked app directories. Vendor cleanup scripts and Apple Installer relocation
can discover and modify unpacked backup apps. Keep configuration backups
separately as `.bckp` files.

Native installers may add services, drivers, system extensions, or other files
outside the Nix store. They may stop running apps, request permissions, or
require a restart. Nix cannot make those effects transactional or automatically
reverse them. Removing a PKG entry does not uninstall the product; use its
vendor's uninstall procedure. Nix rollback does not guarantee a supported vendor
downgrade. PKG-installed apps may also update themselves outside Nix.

Native app copies are writable and may update themselves. Nix records the
bootstrap download, not the version currently installed by a native updater.

### Bundles with signatures in extended attributes

All native DMG installations mount the verified image read-only and copy the app
with `ditto --rsrc --extattr`. This preserves signatures stored in extended
attributes, including VLC's `plugins.dat`. Store-built `.app` artifacts are
useful for extraction checks but are not the deployed copies: the Nix store
cannot retain those extended attributes. Installed bundles retain user write
permission for native updates.

### OpenSpeleo apps

The three OpenSpeleo entries set `removeQuarantine = true`. Activation removes
only the quarantine attribute from those specific native copies. No system-wide
Gatekeeper setting is changed, and vendor signatures are not replaced or treated
as trusted. The source hash pins the exact downloaded bytes. macOS can still
require explicit user approval for an untrusted app.

## Removing previous installations

The initial activation keeps existing Homebrew packages. First list their exact
names and review any running services:

```bash
brew list --formula
brew list --cask
brew services list
```

For a formula, check that its Nix replacement runs and that no remaining Brew
formula depends on it. For example, if Brew's `ripgrep` is installed:

```bash
type -a rg
brew uses --installed --recursive ripgrep
# Only after checking the output above:
brew uninstall --formula ripgrep
```

Keep a formula if another Brew package or service still needs it. Avoid forced
dependency removal, bulk uninstall loops, and `brew autoremove` during the
initial migration. Declaring a CLI package in Nix does not recreate a Brew
service's configuration or data.

Keep Hidden Bar's Homebrew cask registration: it is the declared installation.
Native apps use their existing `/Applications` paths, so do not delete those
bundles as “old copies” after migration. Explicit replacement already preserves
the former bundle in a verified `.zip.bckp` archive. Do not use cask `--zap` or
app-cleanup utilities because they delete settings and app data.

The six PKG products use vendor installers during activation and retain their
vendor uninstall procedures and services.

Keep Android Studio’s SDK at `~/Library/Android/sdk` and the declared Homebrew
`android-platform-tools` cask. The former Nix SDK is no longer selected after
activation and a new login shell; do not delete store paths manually.

Do not enable automatic Homebrew cleanup until all Homebrew-installed items you
intend to keep are represented in its lists. Keeping `cleanup = "none"` is valid
indefinitely; it simply allows additional unmanaged Brew packages.

GNU coreutils are intentionally omitted from the global package list so `cp`,
`ls`, `mv`, `date`, and other basic utilities use macOS's native
implementations. Their behavior can differ from GNU tools; for example,
Cerbero's DMG extraction expects Apple's directory-copy behavior. After
activating this change, open a new shell and check `command -v cp` (expected
`/bin/cp`). Existing build caches with incorrectly nested extracted files still
need a separate repair.

## Normal maintenance

Apply a package-list or configuration edit using the existing lock:

```bash
make install
```

Adding a package from an existing nixpkgs input, such as `gnumake`, uses the
revision already pinned in `flake.lock`; it does not need a lockfile update.
`make lock` runs `nix flake update`, updating all inputs within their declared
branches. It creates the lockfile if missing and does not build or activate the
system. Vendor app hashes remain separate.

Update input revisions, test and build for review, then apply:

```bash
make lock
make test
make build
make install
```

### Determinate maintenance

| Task                                                  | Action                                                                                                           |
| ----------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| Verify client and service                             | `make check-nix`                                                                                                 |
| Upgrade the installed distribution deliberately       | [`sudo determinate-nixd upgrade`](https://docs.determinate.systems/determinate-nix/determinate-nixd/)            |
| Refresh flake inputs including the integration module | `make lock`                                                                                                      |
| Apply a reviewed configuration                        | `make install` with the intended profile                                                                         |
| Collect unreferenced paths                            | `make clean-cache`                                                                                               |
| Set non-secret system Nix options                     | [`determinateNix.customSettings`](https://docs.determinate.systems/determinate-nix/) in the shared Darwin module |
| Recover configuration                                 | Consult the migration manifest and its root-only archive                                                         |

Determinate Nixd owns `/etc/nix/nix.conf`. The Darwin module generates
`/etc/nix/nix.custom.conf` and the pinned registry. User overrides remain
personal. The flake lock pins the module independently of the installed
distribution. Follow the
[module's dependency guidance](https://github.com/DeterminateSystems/determinate#installing-using-our-nix-flake)
when updating its inputs.

Use only Determinate-compatible generations after migration. An older generation
can attempt to reclaim the daemon. Fix the compatible configuration and rebuild
first. Switching distributions back requires a separate recovery procedure.

Keep known-good configuration/lock revisions in version control. To revert,
restore a known-good revision, build it, then switch. Nix package generations do
not roll back Homebrew adoption, changes to user files, app preferences, or
separately downloaded Rustup toolchains.

Homebrew itself is pinned through nix-homebrew's locked input. With mutable taps
enabled, its package catalog and any future Brew packages are not fully
reproducible through the Nix lock. Automatic Brew updates/upgrades are disabled
here; manage Brew updates separately when you start using its package lists.

## References

The supplied HandBrake and Zed links were HTML pages, so their versioned release
assets are used. The supplied 1Password ZIP contains only its downloader; the
complete PKG is used instead, following
[1Password’s deployment guidance](https://support.1password.com/deploy-1password/).
Mutable endpoints currently pin Rambox 2.7.1, 1Password 8.12.38, and NordVPN
10.12.0 by hash. The supplied VS Code commit is version 1.140.0.

- [nix-darwin setup](https://github.com/nix-darwin/nix-darwin)
- [nix-darwin options](https://nix-darwin.github.io/nix-darwin/manual/)
- [nix-homebrew](https://github.com/zhaofengli/nix-homebrew)
- [Nixpkgs Android documentation](https://github.com/NixOS/nixpkgs/blob/master/doc/languages-frameworks/android.section.md)
- [Hidden Bar package](https://github.com/NixOS/nixpkgs/blob/c27cdad491a991b11ed731760aa2ef8db0cb0410/pkgs/by-name/hi/hidden-bar/package.nix)
- [macOS trash package](https://github.com/NixOS/nixpkgs/blob/c27cdad491a991b11ed731760aa2ef8db0cb0410/pkgs/os-specific/darwin/by-name/tr/trash/package.nix)
