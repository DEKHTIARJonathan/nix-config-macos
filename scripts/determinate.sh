# Sourced by setup.sh with errexit, nounset and pipefail. Bash 3.2 compatible.
# Never select a client from an old Darwin generation or Flox for installation.
nix_root=/nix
profiles=$nix_root/var/nix/profiles
nix_client=$profiles/default/bin/nix
local_client=/usr/local/bin/nix
nixd=/usr/local/bin/determinate-nixd
etc=/etc
daemons=/Library/LaunchDaemons
current_system=/run/current-system
determinate_service=systems.determinate.nix-daemon
upstream_service=org.nixos.nix-daemon

# Use Apple utilities even in project shells with competing tools on PATH.
apple() { PATH=/usr/bin:/bin:/usr/sbin:/sbin "$@"; }
as_root() { /usr/bin/sudo "$@"; }
loaded() { apple launchctl print "system/$1" >/dev/null 2>&1; }
present() { [[ -e $1 || -L $1 ]]; }

determinate_state() {
    present "$nixd" || present "$daemons/$determinate_service.plist" ||
        loaded "$determinate_service" ||
        apple pkgutil --pkg-info systems.determinate.Determinate >/dev/null 2>&1
}

existing_nix_state() {
    # A leftover mount point or an unmounted store needs inspection too.
    command -v nix >/dev/null 2>&1 || present "$HOME/.nix-profile/bin/nix" ||
        present "$local_client" || present "$nix_root" ||
        present "$etc/nix" || present "$daemons/$upstream_service.plist" ||
        present "$daemons/org.nixos.darwin-store.plist" ||
        loaded "$upstream_service" || determinate_state
}

identify_nix() {
    [[ -x $nix_client ]] ||
        fail "Missing $nix_client. Run make setup on a fresh Mac or repair the existing installation."
    local version status
    version=$("$nix_client" --version) || {
        status=$?
        printf 'setup: %s --version failed (exit %s). %s\n' "$nix_client" "$status" "$version" >&2
        return "$status"
    }
    printf '%s: %s\n' "$nix_client" "$version"
    case $version in
        'nix (Determinate Nix '[0-9]*') '[0-9]*) distribution=determinate ;;
        'nix (Nix) '[0-9]*|'nix '[0-9]*) distribution=upstream ;;
        *) fail 'Unrecognized Nix distribution. Inspect the default profile before continuing.' ;;
    esac
}

probe_daemon() (
    # NIX_REMOTE sets a default. Personal configuration can override it, and
    # project shells can redirect the socket. Keep the system nix.conf active.
    unset NIX_CONFIG NIX_DAEMON_SOCKET_PATH NIX_STATE_DIR
    NIX_CONF_DIR="$etc/nix" NIX_USER_CONF_FILES='' NIX_REMOTE=daemon "$@"
)

verify_determinate() {
    [[ $distribution == determinate ]] ||
        fail 'Upstream Nix detected. Review the migration guide and run make migrate-nix.'
    [[ -x $nixd ]] && loaded "$determinate_service" ||
        fail 'Determinate Nixd is missing or unavailable. Inspect the installation before retrying.'
    if loaded "$upstream_service"; then
        fail 'Both upstream and Determinate services are loaded. Resolve the daemon conflict before continuing.'
    fi
    [[ -f $etc/nix/nix.conf && ! $etc/nix/nix.conf -ef $etc/static/nix/nix.conf ]] ||
        fail 'Determinate must own a working nix.conf independent of the old Darwin generation.'
    # Keep failure details even when a routine check silences successful stdout.
    local info status
    info=$(probe_daemon "$nix_client" store info "$@") || {
        status=$?
        printf 'setup: Determinate store check failed (exit %s). %s\n' "$status" "$info" >&2
        return "$status"
    }
    printf '%s\n' "$info"
    local selected
    selected=$(command -v nix || :)
    if [[ -n $selected && ! $selected -ef $nix_client ]]; then
        printf 'PATH selects %s. Make uses %s. Check type -a nix in a new terminal after activation.\n' \
            "$selected" "$nix_client" >&2
    fi
}

check_nix() {
    identify_nix
    verify_determinate "$@"
}

check_nix_quiet() {
    # Human-readable store info uses stderr. JSON puts the report on stdout
    # so only the successful report is discarded and warnings stay visible.
    check_nix --json >/dev/null
}

# Follow https://docs.determinate.systems/guides/mdm/ for the endpoint and Team ID.
# Check exactly one leaf identity in each assessment, never an intermediate cert.
verify_package() {
    local assessment signature run=$2
    assessment=$("$run" /usr/sbin/spctl -a -vv -t install "$1" 2>&1) || {
        printf '%s\n' "$assessment" >&2
        fail 'Gatekeeper rejected Determinate.pkg.'
    }
    signature=$("$run" /usr/sbin/pkgutil --check-signature "$1") || fail 'Invalid package signature.'
    printf '%s\n' "$assessment" | apple awk '
        /^origin=/ { count++; if ($0 ~ /^origin=Developer ID Installer: .+ \(X3JQ4VPJZ6\)$/) valid++ }
        END { exit !(count == 1 && valid == 1) }
    ' || fail 'Unexpected or missing Determinate package origin.'
    printf '%s\n' "$signature" | apple awk '
        /^[[:space:]]*1\./ { count++; if ($0 ~ /^[[:space:]]*1\. Developer ID Installer: .+ \(X3JQ4VPJZ6\)$/) valid++ }
        END { exit !(count == 1 && valid == 1) }
    ' || fail 'Unexpected or missing Determinate package signer.'
}

install_determinate() (
    # Bash 3.2 unwinds locals before an EXIT trap. Use subshell variables.
    stage=''
    scratch=$(mktemp -d "${TMPDIR:-/tmp}/nix-macos-setup.XXXXXX")
    trap '
        rm -rf "$scratch"
        if [[ -n $stage ]]; then
            as_root /bin/rm -f "$stage/Determinate.pkg"
            as_root /bin/rmdir "$stage"
        fi
    ' EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    package=$scratch/Determinate.pkg
    apple curl --disable --fail --show-error --silent --location --retry 3 \
        --proto '=https' --proto-redir '=https' --tlsv1.2 --output "$package" \
        https://install.determinate.systems/determinate-pkg/stable/Universal
    verify_package "$package" apple
    # Open the source as the caller, never as root. Recheck the protected
    # copy in case the download changed while sudo requested credentials.
    stage=$(as_root /usr/bin/mktemp -d /var/root/nix-macos-setup.XXXXXX)
    as_root /usr/bin/tee "$stage/Determinate.pkg" < "$package" >/dev/null
    verify_package "$stage/Determinate.pkg" as_root
    as_root /usr/sbin/installer -pkg "$stage/Determinate.pkg" -target /
    hash -r
    for ((attempt = 0; attempt < 15; attempt++)); do
        if [[ -x $nix_client && -x $nixd ]] && loaded "$determinate_service" &&
            ! loaded "$upstream_service" && probe_daemon "$nix_client" store info >/dev/null 2>&1; then
            break
        fi
        sleep 2
    done
    # Repeat with diagnostics even on timeout.
    if [[ ${1:-} == quiet ]]; then
        check_nix_quiet
    else
        check_nix
    fi
)

ensure_nix() {
    if [[ -x $nix_client ]]; then
        check_nix_quiet
        printf 'Determinate Nix ready.\n'
    elif existing_nix_state; then
        fail 'Found existing Nix state. Repair the installation first. Setup will not reinstall over it.'
    else
        printf 'Installing Determinate Nix on a fresh Mac...\n'
        install_determinate quiet
    fi
}

# Keep privileged configuration (possibly including credentials) outside the
# user-writable tree. The private user manifest records its root-only location.
backup_nix() (
    umask 077
    base=$HOME/.local/state/nix-macos-config/nix-migrations
    mkdir -p "$base"
    backup=$(mktemp -d "$base/$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")
    printf 'Migration records: %s\n' "$backup"
    system_backup=$(as_root /usr/bin/mktemp -d /var/root/nix-migration.XXXXXX)
    printf 'System backup: %s\n' "$system_backup" | tee "$backup/manifest"

    # Archive links as links. Also save the bytes behind managed /etc links.
    files=("$etc/nix")
    for file in "$etc"/{bashrc,fstab,profile,synthetic.conf,zprofile,zshenv,zshrc} \
        "$daemons"/org.nixos.*.plist* "$nix_root/receipt.json"; do
        if present "$file"; then files+=("$file"); fi
    done
    as_root /usr/bin/tar -cf "$system_backup/system.tar" "${files[@]}"
    as_root /usr/bin/tar -tf "$system_backup/system.tar" >/dev/null
    for file in "$etc"/{bashrc,profile,zprofile,zshenv,zshrc,nix/nix.conf,nix/registry.json,nix/nix.custom.conf}; do
        if [[ -L $file && -f $file ]]; then
            as_root /bin/cp -pL "$file" "$system_backup/${file##*/}"
            as_root /usr/bin/cmp "$file" "$system_backup/${file##*/}"
        fi
    done

    for file in "$HOME"/{.bash_profile,.bashrc,.profile,.zprofile,.zshenv,.zshrc,.zshrc.local} \
        "${XDG_CONFIG_HOME:-$HOME/.config}/nix"; do
        if present "$file"; then
            cp -RPp "$file" "$backup/"
        fi
    done
    {
        printf 'Nix volume: %s\n' "$volume"
        printf 'Loaded service: %s\n' "$upstream_service"
        for file in "$profiles/default" "$profiles/system" "$current_system" "$etc/nix/nix.conf"; do
            if present "$file"; then ls -ld "$file"; fi
        done
        printf '%s: ' "$nix_client"
        "$nix_client" --version
        # Inventory unrelated clients without invoking a shadowing binary.
        type -a -p nix || :
        for file in "$current_system/sw/bin/nix" "$local_client" "$HOME/.nix-profile/bin/nix"; do
            if present "$file"; then ls -ld "$file"; fi
        done
        apple pkgutil --file-info "$local_client" || :
    } >> "$backup/manifest"
    if apple pkgutil --pkg-info com.floxdev.flox >> "$backup/manifest" 2>/dev/null; then
        printf 'Flox detected. Preserve its files and shared store. Do not run the Flox uninstaller.\n' >&2
    fi
    [[ -s $backup/manifest ]] || fail 'Incomplete migration backup.'
)

nix_volume() {
    apple mount | apple awk -v root="$nix_root" '$2 == "on" && $3 == root && $4 == "(apfs," { print $1 }'
}

migrate_nix() {
    local volume generation=''
    identify_nix
    if [[ $distribution == determinate ]]; then
        verify_determinate
        return
    fi
    if determinate_state; then
        fail 'Found upstream Nix and partial Determinate state. Inspect the existing installation before retrying.'
    fi
    [[ -d $nix_root/store && -f $etc/nix/nix.conf && -f $daemons/$upstream_service.plist ]] &&
        loaded "$upstream_service" || fail 'Cannot identify a working upstream multi-user installation.'
    if [[ -L $etc/nix/nix.conf && ! $etc/nix/nix.conf -ef $etc/static/nix/nix.conf ]]; then
        fail 'Unrecognized nix.conf symlink. Review its owner and target before migrating.'
    fi
    volume=$(nix_volume)
    [[ -n $volume ]] || fail 'Cannot identify the mounted Nix Store APFS volume.'
    if present "$current_system"; then
        generation=$(readlink "$current_system")
        [[ -d $generation ]] || fail 'Broken active Darwin generation.'
    fi
    # Upstream may gate the modern CLI. Query the existing profile through
    # its own daemon before creating backups or downloading the package.
    local upstream_store="$profiles/default/bin/nix-store"
    [[ -x $upstream_store ]] || fail "Missing $upstream_store. Repair the upstream default profile before migrating."
    probe_daemon "$upstream_store" --query --hash "$profiles/default" >/dev/null
    backup_nix
    printf 'Installing Determinate in place. Keep the backups if installation or verification fails.\n'
    install_determinate
    [[ -d $nix_root/store && $(nix_volume) == "$volume" ]] ||
        fail 'Nix Store mount changed. Inspect the migration records before activation.'
    if [[ -n $generation ]]; then
        [[ -d $generation && $current_system -ef $generation ]] ||
            fail 'Previous Darwin generation unavailable. Inspect the migration records before activation.'
    fi
}
