{
  host,
  lib,
  pkgs,
  ...
}:
{
  # The managed host protects /etc/pam.d. Keep macOS authentication intact.
  security.pam.services.sudo_local.enable = false;

  assertions = [
    {
      assertion = host.system == "aarch64-darwin";
      message = "This configuration supports Apple Silicon only; set system in host.nix to aarch64-darwin.";
    }
    {
      assertion = host.username != "CHANGE_ME" && host.username != "";
      message = "Set username in host.nix to your existing macOS account name (id -un).";
    }
  ];

  nixpkgs.hostPlatform = host.system;
  system.primaryUser = host.username;
  system.stateVersion = host.stateVersion;

  # Describe the EXISTING account for modules that need its home directory.
  # This is not a request to create a new macOS account.
  users.users.${host.username}.home = host.homeDirectory or "/Users/${host.username}";

  # Determinate.pkg owns Nix, Nixd and nix.conf. The module disables nix.enable.
  determinateNix = {
    enable = true;
    # Avoid pulling a second Nixd package into builds just for completions.
    shellCompletions.enable = false;
  };

  # nix-darwin builds darwin-rebuild's PATH from the merged profiles. Move
  # Determinate ahead of the previous generation without adding it twice.
  imports = [
    {
      options.environment.profiles = lib.mkOption {
        apply =
          profiles:
          let
            defaultProfile = "/nix/var/nix/profiles/default";
          in
          [ defaultProfile ] ++ lib.remove defaultProfile profiles;
      };
    }
  ];

  # Run before Rosetta, /etc migration and all other activation writes.
  system.activationScripts.preActivation.text = lib.mkBefore ''
    /bin/bash ${./scripts}/setup.sh --check-nix-quiet || exit 1
    # The installer may have left a comment-only file at the module's target.
    ${pkgs.python3}/bin/python3 ${./scripts/prepare_etc.py} nix/nix.custom.conf || exit 1
  '';

  # nix-darwin 26.05 modules/nix/default.nix (handleUnmanaged) can reload
  # org.nixos.nix-daemon from the old default profile on the first switch.
  # Keep normal launchd cleanup, but never restore that competing service.
  system.activationScripts.nix-daemon.text = lib.mkForce "";

  # Homebrew installation management. It remains available for future
  # macOS applications that are missing or unsuitable in nixpkgs.
  nix-homebrew = {
    enableZshIntegration = false;
    enableBashIntegration = false;
    enable = true;
    user = host.username;

    # Adopt an existing Homebrew installation at its standard prefix.
    # nix-homebrew manages Homebrew's own files; it is more than a PATH edit.
    autoMigrate = true;

    # Manage only the native Apple Silicon Homebrew installation.
    enableRosetta = false;

    # Keep existing/custom taps usable during migration. Consequently their
    # contents are NOT pinned by flake.lock. For fully declarative taps,
    # add homebrew-core/homebrew-cask flake inputs with flake = false,
    # declare nix-homebrew.taps, then set mutableTaps = false.
    mutableTaps = true;
  };

  homebrew = {
    enable = true;
    onActivation = {
      # Migration mode: do not uninstall packages absent from these lists.
      # Existing Brew copies may coexist until you explicitly remove them.
      # "uninstall" later makes the lists authoritative, removing unlisted
      # Homebrew packages. Use it only after inventorying everything else.
      cleanup = "none";

      # Rebuilding the Nix configuration does not implicitly upgrade Brew.
      autoUpdate = false;
      upgrade = false;
    };
  };
}
