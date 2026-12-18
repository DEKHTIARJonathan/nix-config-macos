{
  description = "Apple Silicon macOS utilities and applications, managed with nix-darwin";

  inputs = {
    # Keep Determinate's own dependency pins for its published artifacts.
    determinate.url = "https://flakehub.com/f/DeterminateSystems/determinate/3";

    # Matching stable release branches keep nixpkgs and nix-darwin compatible.
    # The Darwin branch includes macOS build fixes.
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-26.05-darwin";

    nix-darwin = {
      url = "github:nix-darwin/nix-darwin/nix-darwin-26.05";
      # Use one shared nixpkgs revision rather than two independent copies.
      inputs.nixpkgs.follows = "nixpkgs";
    };

    # Manages the Homebrew installation itself. The homebrew options in
    # configuration.nix manage its formulae and casks separately.
    nix-homebrew.url = "github:zhaofengli/nix-homebrew";

    home-manager = {
      url = "github:nix-community/home-manager/release-26.05";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  # `nix flake lock` creates flake.lock with the exact input revisions.
  # Keep that generated file alongside these files, preferably in Git.
  # Ordinary rebuilds reuse the lock; `nix flake update` changes it.
  outputs =
    {
      self,
      determinate,
      nixpkgs,
      nix-darwin,
      nix-homebrew,
      home-manager,
      ...
    }:
    let
      host = import ./host.nix;
      appPackages = import ./pkgs/macos-apps.nix { pkgs = self.darwinConfigurations.mac.pkgs; };
      sharedModules = [
        ./darwin-host.nix
        determinate.darwinModules.default
        home-manager.darwinModules.home-manager
        nix-homebrew.darwinModules.nix-homebrew
        ./xcode.nix
        {
          determinateNix.registry.nixpkgs.flake = nixpkgs;
          home-manager = {
            useGlobalPkgs = true;
            useUserPackages = true;
            backupFileExtension = "before-nix";
            extraSpecialArgs = { inherit host; };
            users.${host.username} = {
              home = {
                username = host.username;
                homeDirectory = host.homeDirectory or "/Users/${host.username}";
                stateVersion = "26.05";
              };
              # Skip Home Manager's options.json generation and its store-context warning.
              manual.manpages.enable = false;
            };
          };
        }
      ];
      mkSystem =
        extraModules:
        nix-darwin.lib.darwinSystem {
          # Pass our machine settings to every imported module.
          specialArgs = {
            inherit host;
          };

          modules =
            sharedModules
            ++ extraModules
            ++ [
              ./android.nix
              ./app-installation.nix
              ./configuration.nix
              ./desktop.nix
              { home-manager.users.${host.username} = import ./home.nix; }
            ];
        };
    in
    {
      # Configuration names are independent of the computer's hostname.
      darwinConfigurations = {
        github-runner = nix-darwin.lib.darwinSystem {
          specialArgs = { inherit host; };
          modules = sharedModules ++ [ ./github-runner.nix ];
        };
        lightweight = mkSystem [
          {
            macApps.include = [
              "chrome"
              "gitkraken"
              "lulu"
              "mole"
              "tailscale"
              "the-unarchiver"
              "zed"
            ];
          }
        ];
        mac = mkSystem [
          (
            { pkgs, ... }:
            let
              blaze = pkgs.callPackage ./pkgs/blaze.nix { };
            in
            {
              environment.systemPackages = [ blaze ];
              home-manager.users.${host.username} =
                { lib, ... }:
                {
                  home.activation.blazeToolchain = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
                    run mkdir -p "$HOME/.blaze/toolchain"
                    run ${pkgs.rsync}/bin/rsync -r --ignore-existing \
                      ${blaze}/share/blaze/toolchain/ "$HOME/.blaze/toolchain/"
                  '';
                };
            }
          )
        ];
      };

      # Build one app with `nix build .#signal`; `.src` builds just its download.
      packages.${host.system} = appPackages // {
        android-quest-tools = self.darwinConfigurations.mac.config.system.build.androidQuestTools;
        blaze = self.darwinConfigurations.mac.pkgs.callPackage ./pkgs/blaze.nix { };
        # Available on the first build, without installing the system first.
        nix-output-monitor =
          self.darwinConfigurations.mac.pkgs.callPackage ./pkgs/nix-output-monitor.nix
            { };
      };

      checks.${host.system}.settings =
        let
          pkgs = self.darwinConfigurations.mac.pkgs;
          python = pkgs.python3.withPackages (ps: [ ps.json5 ]);
          home = self.darwinConfigurations.mac.config.home-manager.users.${host.username};
          mkApp = pkgs.callPackage ./pkgs/mk-macos-app.nix { };
          # Exercise the setup command without fetching the Android archive.
          questSetup = self.packages.${host.system}.android-quest-tools.override {
            # Each test starts in its temporary home directory.
            expectedHome = ".";
            source = pkgs.writeShellScriptBin "sdkmanager" ''
              set -eu
              [[ -z "''${REPO_OS_OVERRIDE-}" && -z "''${ANDROID_CLI_BIN-}" ]]
              printf '%s\n' "$ANDROID_HOME" "$ANDROID_SDK_ROOT" "$@" >> "$HOME/requests"
              if [[ -f "$HOME/fail" ]]; then exit 17; fi
              read -r reply
              if [[ "$reply" != y ]]; then exit 0; fi
              cd "$ANDROID_HOME"
              shift 2 # --sdk_root and --install
              for package in "$@"; do
                case "$package" in
                  'build-tools;36.0.0')
                    mkdir -p build-tools/36.0.0/lib
                    for tool in aapt2 apksigner zipalign; do
                      echo fixture > "build-tools/36.0.0/$tool"
                      chmod +x "build-tools/36.0.0/$tool"
                    done
                    echo fixture > build-tools/36.0.0/lib/apksigner.jar
                    ;;
                  'cmdline-tools;latest')
                    mkdir -p cmdline-tools/latest/bin
                    cp "$0" cmdline-tools/latest/bin/sdkmanager
                    ;;
                  'platforms;android-36')
                    mkdir -p platforms/android-36
                    echo fixture > platforms/android-36/android.jar
                    ;;
                  *) exit 2 ;;
                esac
              done
            '';
          };
          # nom reads .drv files directly to display build phases. These have
          # no inputs, so replaying a build never traverses an app closure.
          monitorFixture =
            name:
            builtins.derivation {
              inherit name;
              system = host.system;
              builder = "/bin/sh";
              args = [
                "-c"
                ''echo fixture > "$out"''
              ];
            };
          fixture = {
            pname = "app-discovery-fixture";
            src = pkgs.writeText "unused-fixture-source" "";
          };
          autoApp = mkApp fixture;
          namedApp = mkApp (
            fixture
            // {
              appName = "Renamed.app";
            }
          );
          pkgApp = mkApp (
            fixture
            // {
              format = "dmg-pkg";
              appName = "Fixture.app";
            }
          );
          manualPkg = mkApp (
            fixture
            // {
              format = "dmg-pkg";
              manualInstall = true;
            }
          );
        in
        # Check the effective configuration, including the dedicated runner.
        assert pkgs.lib.all (
          system:
          let
            cfg = system.config;
            etc = cfg.environment.etc;
            path = pkgs.lib.splitString ":" cfg.environment.systemPath;
            defaultBin = "/nix/var/nix/profiles/default/bin";
            pre = cfg.system.activationScripts.preActivation.text;
          in
          cfg.determinateNix.enable
          && !cfg.nix.enable
          && !(cfg.launchd.daemons ? nix-daemon)
          && !(etc ? "nix/nix.conf")
          && etc."nix/nix.custom.conf".enable
          && cfg.determinateNix.registry.nixpkgs.to.path == nixpkgs.outPath
          && !(cfg.environment.variables ? NIX_PATH)
          && builtins.head path == defaultBin
          && pkgs.lib.count (entry: entry == defaultBin) path == 1
          && cfg.system.activationScripts.nix-daemon.text == ""
          && pkgs.lib.hasPrefix "/bin/bash ${./scripts}/setup.sh --check-nix-quiet" pre
          && pkgs.lib.hasInfix "prepare_etc.py nix/nix.custom.conf || exit 1" pre
        ) (builtins.attrValues self.darwinConfigurations);
        # Drivers can stage a PKG without an app; automatic installers still
        # require one, and optional packages must stay out of system packages.
        assert manualPkg.appName == null && manualPkg.installPhase == pkgApp.installPhase;
        assert !(builtins.tryEval (mkApp (fixture // { format = "pkg"; })).drvPath).success;
        assert pkgs.lib.all (
          package: !(package.manualInstall or false)
        ) self.darwinConfigurations.mac.config.environment.systemPackages;
        pkgs.runCommand "mac-config-settings-tests"
          {
            nativeBuildInputs = [
              pkgs._7zz
              pkgs.gnumake
              pkgs.undmg
              python
            ];
            # Exercise generated build commands with local archives, never vendors.
            APP_BUILD_PHASES = pkgs.writeText "app-build-phases.json" (
              builtins.toJSON {
                autoInstall = autoApp.installPhase;
                autoUnpack = autoApp.unpackPhase;
                namedInstall = namedApp.installPhase;
                namedUnpack = namedApp.unpackPhase;
                pkgUnpack = pkgApp.unpackPhase;
                pkgInstall = pkgApp.installPhase;
              }
            );
            NOM_TEST_BIN = "${self.packages.${host.system}.nix-output-monitor}/bin/nom";
            NOM_TEST_ALPHA_DRV = (monitorFixture "alpha.dmg").drvPath;
            NOM_TEST_BETA_DRV = (monitorFixture "beta.dmg").drvPath;
            ZSH_ENV_FILE = "${home.home-files}/.zshenv";
            ZSH_RC_FILE = "${home.home-files}/.config/zsh/nix-zshrc";
            ZSH_HOME_DIRECTORY = home.home.homeDirectory;
            ZSH_TEST_BIN = "${pkgs.zsh}/bin/zsh";
            ANDROID_SYSTEM_PATH = self.darwinConfigurations.mac.config.environment.systemPath;
            QUEST_SETUP = "${questSetup}/bin/android-quest-tools";
            PRE_ACTIVATION_FILE = pkgs.writeText "mac-config-pre-activation.sh" self.darwinConfigurations.mac.config.system.activationScripts.preActivation.text;
            DEBLOAT_ACTIVATION_FILE = pkgs.writeText "mac-config-debloat.sh" self.darwinConfigurations.mac.config.system.activationScripts.debloat.text;
            DEBLOAT_USERNAME = host.username;
          }
          ''
            cp ${./Makefile} Makefile
            cp -R ${./scripts} scripts
            cp -R ${./settings} settings
            cp -R ${./tests} tests
            python3 -B -m unittest discover -s tests -v
            touch "$out"
          '';
    };
}
