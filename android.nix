{
  host,
  lib,
  pkgs,
  ...
}:
let
  # Share Android Studio's writable SDK with command-line builds.
  homeDirectory = host.homeDirectory or "/Users/${host.username}";
  androidSdkRoot = "${homeDirectory}/Library/Android/sdk";
in
{
  # Preserve the existing package allowance for the rest of the configuration.
  nixpkgs.config.allowUnfree = true;

  # Keep native/Nix commands first, then SDK tools, then the Homebrew fallback.
  environment.systemPath = lib.mkOrder 1400 [
    "${androidSdkRoot}/platform-tools"
    "${androidSdkRoot}/cmdline-tools/latest/bin"
  ];

  environment.systemPackages = [
    # Default Java runtime and development tools, including Android tooling.
    pkgs.jdk21

    # Keep JDK 25 available without overriding JDK 21's commands on PATH.
    (lib.lowPrio pkgs.jdk25)
  ];

  environment.variables = {
    # Read by command-line Android tooling and Gradle in normal shells.
    ANDROID_HOME = androidSdkRoot;

    # Deprecated upstream, retained for older tools that still read it.
    # Both variables intentionally point at the same SDK.
    ANDROID_SDK_ROOT = androidSdkRoot;

    JAVA_HOME = "/Library/Java/JavaVirtualMachines/nix-jdk-21.jdk/Contents/Home";
    JAVA_21_HOME = "/Library/Java/JavaVirtualMachines/nix-jdk-21.jdk/Contents/Home";
    JAVA_25_HOME = "/Library/Java/JavaVirtualMachines/nix-jdk-25.jdk/Contents/Home";
  };

  # Finder-launched IDEs and Gradle use macOS JDK discovery, independently of
  # shell variables. Register complete bundles, including their Info.plist.
  # Only our own links are updated; unrelated Java installations are preserved.
  system.activationScripts.postActivation.text = lib.mkBefore ''
    ${pkgs.python3}/bin/python3 ${./scripts/register_java.py} \
      --jdk21 ${lib.escapeShellArg pkgs.jdk21.bundle} \
      --jdk25 ${lib.escapeShellArg pkgs.jdk25.bundle}
  '';

  # Install SDK components and accept their licenses through Android Studio.
  # Finder-launched IDEs may need this SDK selected explicitly in their settings.
}
