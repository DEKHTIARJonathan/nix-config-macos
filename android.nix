{
  host,
  lib,
  pkgs,
  ...
}:
let
  # Share Android Studio's writable SDK with command-line builds.
  homeDirectory = host.homeDirectory or "/Users/${host.username}";
  sdkDirectory = "Library/Android/sdk";
  androidSdkRoot = "${homeDirectory}/${sdkDirectory}";

  # Use the SDK Manager archive pinned by flake.lock.
  repo = lib.importJSON "${pkgs.path}/pkgs/development/mobile/androidenv/repo.json";
  tools = repo.packages.cmdline-tools.${repo.latest.cmdline-tools};
  darwin = lib.findSingle (
    a: a.os == "macosx"
  ) (throw "Missing macOS SDK tools") (throw "Ambiguous macOS SDK tools") tools.archives;
  archive = pkgs.fetchurl { inherit (darwin) url sha1; };
  bootstrap = pkgs.runCommand "android-command-line-tools" { } ''
    ${pkgs.unzip}/bin/unzip -q ${archive}
    mv cmdline-tools "$out"
  '';

  # Use a temporary SDK Manager only to provision a missing writable copy.
  mkQuestTools = lib.makeOverridable (
    {
      expectedHome ? homeDirectory,
      source ? bootstrap,
    }:
    pkgs.writeShellScriptBin "android-quest-tools" ''
      set -euo pipefail
      # Never execute a user-writable SDK Manager as root or populate another SDK.
      if [[ $EUID == 0 || "$HOME" != /* || ! -O "$HOME" || ! "$HOME" -ef ${lib.escapeShellArg expectedHome} ]]; then
        echo "Run android-quest-tools as the configured user with the home directory from host.nix." >&2
        exit 1
      fi
      # Cross-platform SDK downloads and CLI overrides do not belong in this Mac's SDK.
      unset REPO_OS_OVERRIDE ANDROID_CLI_BIN
      export ANDROID_HOME="$HOME/${sdkDirectory}"
      export ANDROID_SDK_ROOT="$ANDROID_HOME"
      export JAVA_HOME=${pkgs.jdk21.home}
      export PATH="/usr/bin:/bin:$PATH"
      mkdir -p "$ANDROID_HOME"
      cd "$ANDROID_HOME"

      manager="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
      has_file() {
        [[ -f "$1" && -s "$1" ]]
      }
      has_tool() {
        has_file "$1" && [[ -x "$1" ]]
      }
      build_tools_ready() {
        local tools=build-tools/36.0.0
        # apksigner is a launcher. The signing implementation is in its JAR.
        has_tool "$tools/aapt2" && has_tool "$tools/apksigner" &&
          has_file "$tools/lib/apksigner.jar" && has_tool "$tools/zipalign"
      }
      packages=()
      build_tools_ready || packages+=('build-tools;36.0.0')
      installer="$manager"
      if ! has_tool "$manager"; then
        packages+=('cmdline-tools;latest')
        installer=${source}/bin/sdkmanager
      fi
      has_file platforms/android-36/android.jar || packages+=('platforms;android-36')
      if (( ''${#packages[@]} )); then
        "$installer" --sdk_root="$ANDROID_HOME" --install "''${packages[@]}"
        # SDK Manager can report success even when a license is declined.
        if ! build_tools_ready || ! has_tool "$manager" || ! has_file platforms/android-36/android.jar; then
          echo "Quest SDK setup incomplete in $ANDROID_HOME. Review the SDK Manager output and retry." >&2
          exit 1
        fi
      fi
    ''
  );
  questTools = mkQuestTools { };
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

    questTools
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

  system.build.androidQuestTools = questTools;
}
