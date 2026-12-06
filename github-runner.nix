# Native host tools for the Apple Silicon GitHub Actions service.
{ pkgs, ... }:
{
  imports = [ ./app-installation.nix ];

  # macOS reads these system-wide exceptions from the root account's defaults.
  system.activationScripts.postActivation.text = ''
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
    ffmpeg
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
