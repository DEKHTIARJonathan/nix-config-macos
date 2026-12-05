# Native host tools for the Apple Silicon GitHub Actions service.
{ pkgs, ... }:
{
  imports = [ ./app-installation.nix ];

  macApps.include = [
    "mole"
    "the-unarchiver"
    "zed"
  ];

  environment.systemPackages = with pkgs; [
    bash
    cmake
    curl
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
