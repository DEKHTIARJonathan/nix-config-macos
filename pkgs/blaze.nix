{ fetchurl, stdenvNoCC }:

stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "blaze";
  version = "0.20261202.1";

  src = fetchurl {
    url = "https://github.com/indexable-inc/blaze/releases/download/v${finalAttrs.version}/blaze-v${finalAttrs.version}-aarch64-apple-darwin.tar.xz";
    hash = "sha256-ruRraIHS0nbPv4sUauu5BsrAzobaqfjly/09caBeYAg=";
  };

  dontConfigure = true;
  dontBuild = true;
  dontFixup = true;
  installPhase = ''
    runHook preInstall
    mkdir -p "$out/bin" "$out/share/blaze"
    cp -P blaze blaze-* "$out/bin/"
    cp -R toolchain LICENSE-* "$out/share/blaze/"
    runHook postInstall
  '';

  meta.platforms = [ "aarch64-darwin" ];
})
