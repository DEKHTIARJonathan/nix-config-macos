# Machine-specific settings. Start here; the other files rarely need editing.
{
  # REQUIRED: replace with the output of `id -un` on your Mac.
  username = "jonathan";

  # Apple Silicon only. Keep this value when adapting to another Mac.
  system = "aarch64-darwin";

  # Compatibility defaults for a NEW nix-darwin installation.
  # Keep this value when updating packages. It is not a package version.
  # If adapting an existing nix-darwin configuration, preserve its value.
  stateVersion = 7;

  # Optional: uncomment if your existing home directory is elsewhere.
  # homeDirectory = "/Users/yourname";
}
