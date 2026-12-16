#!/bin/bash
# Bootstrap with macOS's built-in Bash and utilities; no Nix/Python/Brew needed.
set -euo pipefail

fail() {
    printf 'setup: %s\n' "$*" >&2
    exit 1
}

developer_tools_ready() {
    xcrun clang --version >/dev/null 2>&1 &&
        xcrun --sdk macosx --show-sdk-path >/dev/null 2>&1 &&
        git --version >/dev/null 2>&1 &&
        make --version >/dev/null 2>&1
}

ensure_developer_tools() {
    if developer_tools_ready; then
        printf 'Apple command-line developer tools are ready.\n'
        return
    fi

    # A selected but broken installation needs repair, not an automatic switch
    # away from the user's chosen Xcode or silent acceptance of its license.
    if xcode-select -p >/dev/null 2>&1; then
        fail 'The selected Apple developer tools are not usable. Complete Xcode first-launch setup or repair the Command Line Tools, then rerun setup.'
    fi

    printf 'Installing Apple Command Line Tools. Complete the macOS installation dialog; setup will wait (up to 30 minutes). Ctrl-C cancels.\n'
    xcode-select --install
    local attempt
    for ((attempt = 0; attempt < 180; attempt++)); do
        if developer_tools_ready; then
            return
        fi
        sleep 10
    done
    fail 'Command Line Tools are still unavailable. Finish their installation, then rerun setup.'
}

source "$(dirname "${BASH_SOURCE[0]}")/determinate.sh"

main() {
    [[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] ||
        fail 'Run setup in a native Apple Silicon macOS terminal (not under Rosetta).'
    [[ $# -le 1 ]] || fail 'Expected at most one operation.'
    case ${1:-} in
        --check-nix) check_nix; return ;;
        --check-nix-quiet) check_nix >/dev/null; return ;;
        --migrate-nix|'') ;;
        *) fail 'Usage: setup.sh [--check-nix | --check-nix-quiet | --migrate-nix]' ;;
    esac
    [[ $(id -u) != 0 ]] || fail 'Run setup as your normal user, without sudo; installers request elevation when needed.'

    if [[ ${1:-} == --migrate-nix ]]; then
        developer_tools_ready || fail 'Repair the Apple developer tools before migration.'
        migrate_nix
        printf 'Check with make check-nix, then run make test-nix, make build and make install for your profile.\n'
        return
    fi

    ensure_developer_tools
    ensure_nix
    printf '\nSetup complete. Review host.nix and settings/git.json. Sign in to the Mac App Store for Xcode.\n'
    printf 'Run make check-nix, make test-nix, make build and make install for your profile.\n'
    printf 'Homebrew, configured tools/apps, and Rosetta are handled by make install.\n'
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    main "$@"
fi
