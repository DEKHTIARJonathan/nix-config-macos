{ ... }:
{
  homebrew.masApps.Xcode = 497799835;

  # nix-darwin runs postActivation after the Homebrew Bundle install.
  system.activationScripts.postActivation.text = ''
    xcodeDeveloper=/Applications/Xcode.app/Contents/Developer
    if [ ! -x "$xcodeDeveloper/usr/bin/xcodebuild" ]; then
      echo "Xcode is missing from /Applications. Sign in to the Mac App Store and retry activation." >&2
      exit 1
    fi
    if [ "$(/usr/bin/xcode-select --print-path)" != "$xcodeDeveloper" ]; then
      /usr/bin/xcode-select --switch "$xcodeDeveloper" || exit 1
    fi
    if ! /usr/bin/xcodebuild -license check >/dev/null 2>&1; then
      /usr/bin/xcodebuild -license accept || exit 1
    fi
    if ! /usr/bin/xcodebuild -checkFirstLaunchStatus; then
      /usr/bin/xcodebuild -runFirstLaunch || exit 1
      /usr/bin/xcodebuild -checkFirstLaunchStatus || exit 1
    fi
  '';
}
