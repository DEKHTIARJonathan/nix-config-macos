# Shared inventory for DMG/ZIP app bundles and native PKG installers.
# Set hash = lib.fakeHash when updating; build, copy Nix's reported hash,
# and build again to verify the download and installation layout.
{ lib }:
{
  android-studio = {
    url = "https://edgedl.me.gvt1.com/android/studio/install/2026.2.1.8/android-studio-rabbit1-mac_arm.dmg";
    hash = "sha256-FtSg+KUkE7UYafwY1b3N+c7NOGFc17t88U1RuZ0v71Q=";
  };

  ariane = {
    url = "https://github.com/Ariane-s-Line/Ariane-Release/releases/download/26.4.1/Ariane-26.4.1-MACOS-M-SERIES-AARCH64.dmg";
    hash = "sha256-E1tDRd4jwGt6CnBcVcFSsV05OOosLbfanTRT05TGbBg=";
  };

  bazecor = {
    url = "https://github.com/Dygmalab/Bazecor/releases/download/v1.10.0/Bazecor-1.10.0-arm64.dmg";
    hash = "sha256-Ah7J42TWPE+z2QDxI8S1Us0gs1bYRxpWiX1cgI4Vqkg=";
  };

  bionic = {
    url = "https://lmstudio.ai/download/bionic/latest/darwin/arm64";
    hash = "sha256-YwOLh7S68fHcMCBiP5f3ByVJBbpkJnwfHsiqFHc3PU8=";
  };

  brave = {
    url = "https://referrals.brave.com/latest/Brave-Browser.dmg";
    hash = "sha256-1EzYskWUQCcbU8jbjwHmiiCqccf/bFElx8lbXWBKRtI=";
  };

  brother-scanner = {
    # Explicit installation only; no /Applications app is expected.
    manualInstall = true;
    format = "dmg-pkg";
    url = "https://download.brother.com/welcome/dlf106898/Brother_ScannerDrivers_ICA_1_16_0.dmg";
    hash = "sha256-rCTcnvUEMAmy8mRuBIYYg9gbrrbR0TE5sWhgKLgPWcA=";
  };

  chrome = {
    url = "https://dl.google.com/tag/s/appguid%3DCOM.GOOGLE.CHROME%26iid%3D%7BA28A17CD-130C-A433-15D3-6C506FCA1744%7D%26brand%3DGGRO/chrome/mac/universal/stable/googlechrome.dmg";
    hash = "sha256-eWAzaTQTey2Zk8z+48cqKTbg7zZmdrz2Lp+IhoWFd+0=";
  };

  db-browser-for-sqlite = {
    url = "https://github.com/sqlitebrowser/sqlitebrowser/releases/download/v3.13.1/DB.Browser.for.SQLite-v3.13.1.dmg";
    hash = "sha256-pkHPv8ws5gnwfeRKNRNNq1NIXswY5tmvope1FNdL114=";
  };

  # docker-desktop = {
  #   url = "https://desktop.docker.com/mac/main/arm64/Docker.dmg";
  #   hash = "sha256-Dt5/mRe1XDlqF7A8Bpyt9Fen0hkEvCZMbTmP4TLaf7k=";
  # };

  firefox = {
    url = "https://download.mozilla.org/?product=firefox-latest-ssl&os=osx&lang=en-US";
    hash = "sha256-+ZL0QHfvuAHQEbeTDYdnaDKBZT0bfKjBfA6CUcK2WDU=";
  };

  frameforge = {
    url = "https://github.com/OpenSpeleo/FrameForge-Releases/releases/download/v1.2.0/FrameForge_1.2.0_aarch64.dmg";
    hash = "sha256-Qj+hjvq7GxCjFhg1ICfpH8s3iyAkxqbvuzVK7+2CCNM=";
    removeQuarantine = true;
  };

  gitkraken = {
    url = "https://api.gitkraken.dev/releases/production/darwin/arm64/active/installGitKraken.dmg";
    hash = "sha256-5u0X7wMrGKMl5GxtkWYVj+TOYh5fg3IsNnfxRBvz4B4=";
  };

  gl-kvm = {
    url = "https://static.gl-inet.com/edge-app-staging/kvm-mac/1.6.0-release/1789007253290/gl-kvm-1.6.0-release1.dmg";
    hash = "sha256-nWLt2AliPK8jgvbZ8Q9TYQoF/NFDwbFTkRVWL89BQog=";
  };

  google-earth-pro = {
    # Explicit Intel exception: the Apple Silicon host needs Rosetta 2.
    format = "dmg-pkg";
    url = "https://dl.google.com/earth/client/advanced/current/GoogleEarthProMac-Intel.dmg";
    hash = "sha256-MFFwkV8IxmTAOS44XZtbhvB6dCnzLggPXz9raqiSUoA=";
    appName = "Google Earth Pro.app";
  };

  handbrake = {
    url = "https://github.com/HandBrake/HandBrake/releases/download/1.11.2/HandBrake-1.11.2.dmg";
    hash = "sha256-Sv4nqqd6e7sNzaGjNdlqX1NknyZJ+4TeaYL/7MNd6dc=";
  };

  insta360-studio = {
    format = "zip-pkg";
    url = "https://wassets.insta360.com/common/f8aaff945c6c43b5908a352329d4aa43/Insta360_Studio_6.0.6_release_insta360(RC_build99)_20260929_153449_signed_1790668492358.zip";
    hash = "sha256-qYyyqSUudzDQ6cBzfVXHTAa5mTcvrawLRJK52Dlaaxc=";
    appName = "Insta360 Studio.app";
  };

  kiri = {
    url = "https://github.com/libracoder/kiri/releases/download/v0.3.2/Kiri-0.3.2-arm64.dmg";
    hash = "sha256-cob6HxwGNAmeVoHOmwTwumG8WZqSPAxEyQ7djfdSenc=";
  };

  lm-studio = {
    url = "https://lmstudio.ai/download/latest/darwin/arm64";
    hash = "sha256-YFpFRj7sE8Eimy7ARPSgn4qfCw1P0lBpMgfOuafCw80=";
  };

  lulu = {
    url = "https://github.com/objective-see/LuLu/releases/download/v4.5.1/LuLu_4.5.1.dmg";
    hash = "sha256-mPTTQn9Mb8z5aA/tIoeb6Qpa6B6A64YWwddYdVtrtiQ=";
  };

  mole = {
    url = "https://mole.fit/download";
    hash = "sha256-ddhHGxA9/JEqxMv2YQgt9rR932rCTirIKnOL9dUAbQ4=";
  };

  nordvpn = {
    format = "pkg";
    url = "https://downloads.nordcdn.com/apps/macos/generic/NordVPN-OpenVPN/latest/NordVPN.pkg";
    hash = "sha256-fYZdZLod6o548fTrOFRH/eF40szfg8a+A/bkVd96/ic=";
    appName = "NordVPN.app";
  };

  onepassword = {
    format = "pkg";
    # The supplied ZIP contains only a downloader. This is the full installer
    # recommended for managed deployments by support.1password.com.
    url = "https://downloads.1password.com/mac/1Password.pkg";
    hash = "sha256-GqXU4pY4lvrna4QrT/lFOpUlLbmvCBofdyyXLaoLhKY=";
    appName = "1Password.app";
  };

  protonvpn = {
    url = "https://protonvpn.com/download/macos/6.5.1/ProtonVPN_mac_v6.5.1.dmg";
    hash = "sha256-1QpJ8UxQsO+K1oqJ/JaF1WmbotT5LLTDQxcpG0JUNfg=";
  };

  qgis = {
    # Explicit Intel exception: the Apple Silicon host needs Rosetta 2.
    url = "https://download.qgis.org/downloads/macos/pr/qgis_pr_final-4_2_3.dmg";
    hash = "sha256-zzrz09IooOKgq3+2s3BSrngGTQrvk7EvQfm9ck/SNAE=";
  };

  rambox = {
    url = "https://github.com/ramboxapp/download/releases/download/v3.2.0/Rambox-3.2.0-mac.dmg";
    hash = "sha256-OMyLGfsnL6CRnCUpc882Dh7m9Wrcam57Cz9Mq7DsEnM=";
  };

  raycast = {
    url = "https://www.raycast.com/download/mac";
    hash = "sha256-Ub1WiK13dClIhzFypTgvjSUOJLoeUMSoxRKhruBXmsM=";
  };

  rodecaster-app = {
    format = "zip-pkg";
    url = "https://update.rode.com/rc-app/RODECaster_App_MACOS.zip";
    hash = "sha256-PaaEXD+FtGX77YW7I0Ug+W/DotzPRi6DB6Elj/3sCKA=";
    appName = "RODECaster App.app";
  };

  signal = {
    url = "https://updates.signal.org/desktop/signal-desktop-mac-universal-8.29.0.dmg";
    hash = "sha256-K58n4W/WOVPQSMX9S/qlM4M4jAgotl731zZL4H7tMpI=";
  };

  slack = {
    url = "https://slack.com/api/desktop.latestRelease?arch=universal&redirect=true&variant=dmg";
    hash = "sha256-dT5Qajl3sBBpRcmsVJrhL3QIPBo51lwhgbKOPLmbc5A=";
  };

  speleodb-compass-sidecar = {
    url = "https://github.com/OpenSpeleo/speleodb_compass_sidecar/releases/download/v26.9.23/SpeleoDB.Compass.Sidecar_26.9.23_aarch64.dmg";
    hash = "sha256-kPLC3B/m8XtOWmO6cb3s4oYHW9ZnK45kuk0fqEYYUSI=";
    removeQuarantine = true;
  };

  tailscale = {
    format = "pkg";
    url = "https://pkgs.tailscale.com/stable/Tailscale-latest-macos.pkg";
    hash = "sha256-BrM0+EzHhcdZwi9FardqvMouE5iMUzKXl1QGUYiLo9s=";
    appName = "Tailscale.app";
  };

  the-unarchiver = {
    url = "https://dl.devmate.com/com.macpaw.site.theunarchiver/TheUnarchiver.dmg";
    hash = "sha256-L+gRjQhdY4n0a1z2TWiFPTFo13g4kMZZ74u0drAl3VA=";
  };

  titanmesh = {
    url = "https://github.com/OpenSpeleo/TitanMesh-Releases/releases/download/v1.1.0/titanmesh-v1.1.0-macos-universal.dmg";
    hash = "sha256-aWzjouiCxBo/07yB2YN5ce1/c30wQ1wu1QYOw5odVpQ=";
    removeQuarantine = true;
  };

  tmog = {
    url = "https://tmog.org/rtm/downloads/TMOG-Task-Manager-1.0.0-20260923234339-macOS-universal.dmg";
    hash = "sha256-eMSC5Zjhb6W0eeBalgmjpMH3jfzpYEaL6nfw+5gYmJU=";
  };

  vlc = {
    url = "https://get.videolan.org/vlc/3.0.24/macosx/vlc-3.0.24-universal.dmg";
    hash = "sha256-LI6J9/QuU8L7Doe236ObSfE2SyUICqouR2rHTA176zw=";
  };

  vscode = {
    url = "https://code.visualstudio.com/sha/download?build=stable&os=darwin-arm64-dmg";
    hash = "sha256-eWpWqZwMGT0QiLjxt4paWpHrkJtkAiV7qqwRSWbGjeY=";
  };

  vscodium = {
    url = "https://github.com/VSCodium/vscodium/releases/download/1.143.17232/VSCodium.arm64.1.143.17232.dmg";
    hash = "sha256-2i2ROFrnNZSxMgi8nfIM9NkFqU+EeWozuz4JFiSB5HU=";
  };

  # whatsapp = {
  #   url = "https://web.whatsapp.com/desktop/mac_native/release/?configuration=Release";
  #   hash = "sha256-kT1VUqULK/SnEX9QpGcPWsmRMLPHjAsIu5hKYQUfz+0=";
  # };

  zapfast = {
    url = "https://github.com/crmne/zapfast/releases/download/v0.22.1/zapfast-v0.22.1-macos-universal.dmg";
    hash = "sha256-dg7/Zjj6VNdYFtnqvDB0TL/H+9l3prGJG7VgwDPXHWc=";
  };

  zed = {
    # download-success is an HTML page; use the matching release asset.
    url = "https://github.com/zed-industries/zed/releases/download/v1.22.0/Zed-aarch64.dmg";
    hash = "sha256-taWmmE8x/vE4cmigdrCRlUSiiFDFz3zX9r9p5gEZf90=";
  };
}
