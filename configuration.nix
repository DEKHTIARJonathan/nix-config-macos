{
  config,
  host,
  lib,
  pkgs,
  ...
}:
{
  # Intel-only vendor installers need Rosetta even when their payload is ARM64.
  # Probe actual execution support so later switches skip a working installation.
  system.activationScripts.preActivation.text = ''
    if ! /usr/bin/arch -x86_64 /usr/bin/true >/dev/null 2>&1; then
      echo "Installing Rosetta for Intel application compatibility..."
      if ! /usr/sbin/softwareupdate --install-rosetta --agree-to-license; then
        echo "Rosetta installation failed; retry activation after resolving the error." >&2
        exit 1
      fi
      if ! /usr/bin/arch -x86_64 /usr/bin/true >/dev/null 2>&1; then
        echo "Rosetta installation finished, but Intel execution still fails." >&2
        exit 1
      fi
    fi

    # Adopt an unmanaged bashrc only after preserving it; never touch managed links.
    ${pkgs.python3}/bin/python3 ${./scripts/prepare_etc.py} bashrc || exit 1
  '';

  # macOS's default shell. System initialization loads the persistent Nix
  # paths automatically; no `nix develop` or per-terminal activation needed.
  # Home Manager manages personal Zsh and Git configuration in home.nix.
  programs.zsh.enable = true;
  programs.zsh.interactiveShellInit = ''
    fpath=(${config.nix-homebrew.package}/completions/zsh $fpath /opt/homebrew/share/zsh/site-functions)
  '';
  # Keep Brew-only tools available without prepending old Brew CLI copies.
  environment.systemPath = lib.mkAfter [
    "/opt/homebrew/bin"
    "/opt/homebrew/sbin"
  ];

  # These packages are installed persistently for the machine's users.
  # Names below are nixpkgs attributes, which can differ from Brew names.
  # Package versions come from flake.lock's nixpkgs revision. To change a
  # version, select a versioned attribute or update that input deliberately.
  # Use macOS's native core utilities (cp, ls, mv, date, etc.). Installing
  # GNU coreutils here shadows them and can break macOS-specific build scripts.
  environment.systemPackages = with pkgs; [
    # Parser generator for GStreamer. The macOS version is too old.
    bison

    # CLI tool that moves files or folder to the trash
    # The SAME ali-rantakari macOS utility as the Homebrew `trash` formula.
    # Use the Darwin package, not the unrelated Linux/XDG trash-cli utility.
    darwin.trash

    # Play, record, convert, and stream select audio and video codecs
    ffmpeg

    # Scanner generator for GStreamer
    flex

    # Distributed revision control system
    # Home Manager restores the captured global Git settings.
    git

    # Git extension for versioning large files
    # Run `git lfs install --local` in repositories that need LFS filters.
    git-lfs

    # GNU Make for the repository's build, install, and test targets.
    gnumake

    # Open-source build automation tool based on the Groovy and Kotlin DSL
    # Existing projects should normally use their own ./gradlew wrapper.
    gradle

    # Improved top (interactive process viewer)
    htop

    # Update of iperf: measures TCP, UDP, and SCTP bandwidth
    iperf3

    # Lightweight and flexible command-line JSON processor
    jq

    # Build system used by the GStreamer SDK
    meson

    # x86 assembler required by FFmpeg builds targeting x86
    nasm

    # Ambitious Vim-fork focused on extensibility and agility
    # Existing ~/.config/nvim files remain user-managed.
    neovim

    # Nix language server with incremental analysis
    nil

    # Small build system for use with gyp or CMake
    ninja

    # Nix language server backed by the Nix evaluator
    nixd

    # Nix formatter used by the system-language prek hook.
    nixfmt

    # Discover library compiler and linker flags for builds such as FFmpeg
    pkg-config

    # Python interpreter for shells and development tools
    python3

    # Search tool like grep and The Silver Searcher
    ripgrep

    # Rust toolchain installer
    # Preserves your choice of Rustup. Nix manages this installer and its
    # command proxies; Rustup manages toolchains under ~/.rustup separately.
    # Run `rustup default stable` once if you do not already have a toolchain.
    # Use `rustup update` for those toolchains, not `rustup self update`.
    # We intentionally do not also install pkgs.rustc or pkgs.cargo, which
    # would compete with Rustup's rustc/cargo proxies on PATH.
    rustup

    # Static analysis and lint tool, for (ba)sh scripts
    shellcheck

    # Display directories as trees (with optional color/HTML output)
    tree

    # Run a command repeatedly and display its output.
    watch

    # Download files over HTTP, HTTPS, and FTP.
    wget

    # Compress and decompress XZ and LZMA archives.
    xz
  ];

  fonts.packages = [ pkgs.meslo-lgs-nf ];

  # Apply the requested preset on every activation, after Homebrew and user setup.
  # Run as the configured user so debloat targets the correct GUI domain/home.
  system.activationScripts.debloat.text = ''
    echo "Applying debloat balanced preset..."
    launchctl asuser "$(id -u ${lib.escapeShellArg host.username})" \
      sudo -u ${lib.escapeShellArg host.username} --set-home \
      env PATH=/usr/bin:/bin:/usr/sbin:/sbin \
      ${pkgs.python3}/bin/python3 ${lib.escapeShellArg "${config.homebrew.prefix}/bin/debloat"} --preset balanced || exit 1
  '';
  system.activationScripts.postActivation.text = lib.mkAfter config.system.activationScripts.debloat.text;

  # Native apps and frequently updated CLIs maintained outside the Nix store.
  homebrew = {

    masApps."Blackmagic Disk Speed Test" = 425264550;

    taps = [
      "oleksandrkrupko/debloat"
      "oven-sh/bun"
    ];
    brews = [
      # Upgrade these independently of Nix with `brew upgrade bun cmake gh jj node prek uv`.
      "arduino-cli" # Arduino board management, sketch compilation, and uploads.
      "awscli" # AWS CLI v2.
      "cmake" # Cross-platform build system generator.
      "gh" # GitHub CLI; existing login stays user-managed (`gh auth login` if needed).
      "herdr"
      "jj" # Jujutsu, a Git-compatible version control system.
      "mactop"
      "node" # Includes npm; Homebrew owns both.
      "oleksandrkrupko/debloat/debloat" # Interactive macOS service management.
      "oven-sh/bun/bun" # JavaScript runtime, bundler, and package manager.
      "parallel" # GNU Parallel for running commands concurrently.
      "prek" # Fast Git hook manager, drop-in alternative to pre-commit.
      "railway"
      "rsync" # Efficient file synchronization and transfer.
      "sccache" # Shared compiler cache for Rust and C/C++ builds.
      "uv" # Python dependency environments, including make test.
    ];
    casks = [
      "android-platform-tools" # Fallback adb/fastboot; Android Studio SDK tools take precedence.
      "azure-cli" # Microsoft Azure CLI.
      "claude-code"
      "codex"
      "ghostty"
      "hiddenbar"
    ];

  };
}
