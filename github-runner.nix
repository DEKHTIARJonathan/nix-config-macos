# Native host tools for the Apple Silicon GitHub Actions service.
{
  host,
  lib,
  pkgs,
  ...
}:
{
  imports = [ ./app-installation.nix ];

  # Run after xcode.nix selects Xcode and completes first launch.
  system.activationScripts.postActivation.text = lib.mkAfter ''
    runnerUser=${lib.escapeShellArg host.username}
    runnerMetalReady() {
      /usr/bin/sudo -H -u "$runnerUser" /usr/bin/xcrun --sdk macosx metal --version &&
        /usr/bin/sudo -H -u "$runnerUser" /usr/bin/xcrun --sdk macosx --find metallib
    }
    if ! runnerMetalReady >/dev/null 2>&1; then
      /usr/bin/sudo -H -u "$runnerUser" /usr/bin/xcodebuild -downloadComponent MetalToolchain || exit 1
      runnerMetalReady || exit 1
    fi

    # macOS reads these system-wide exceptions from the root account's defaults.
    ${pkgs.python3}/bin/python3 ${./scripts}/configure_runner_network.py 192.168.0.0/16 || exit 1
  '';

  macApps.include = [
    "mole"
    "the-unarchiver"
    "zed"
  ];

  environment.systemPackages = with pkgs; [
    bash
    bison
    cmake
    curl
    flex
    gh
    git
    git-lfs
    gnumake
    jq
    ninja
    perl
    pkg-config
    python3
    rsync
    rustup
    unzip
    xz
    zip
    zstd
  ];
}
