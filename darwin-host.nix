{ host, lib, ... }:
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

  # Set false in host.nix for an externally managed Nix distribution.
  nix.enable = host.manageNix;
  nix.settings = lib.mkIf host.manageNix {
    # Required by the `nix` commands and flake-based configuration here.
    experimental-features = [
      "flakes"
      "nix-command"
    ];
  };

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
