{
  config,
  lib,
  pkgs,
  host,
  ...
}:
let
  python = pkgs.python3.withPackages (ps: [ ps.json5 ]);
  # Playwright 1.61.1 requires these browser revisions; nixpkgs currently ships
  # older ones. Keep the upstream Apple Silicon archive layouts unchanged.
  playwrightWebkitRevision = "2311";
  playwrightWebkit = pkgs.fetchzip {
    name = "playwright-webkit-${playwrightWebkitRevision}-darwin-arm64";
    url = "https://cdn.playwright.dev/dbazure/download/playwright/builds/webkit/${playwrightWebkitRevision}/webkit-mac-15-arm64.zip";
    hash = "sha256-glVkYnthOFBPp1gZXTue9WwjP+oCgQpq6j9Mlm/bjmg=";
    stripRoot = false;
  };
  playwrightChromiumRevision = "1228";
  playwrightChromiumVersion = "149.0.7827.55";
  playwrightChromiumHeadless = pkgs.fetchzip {
    name = "playwright-chromium-headless-shell-${playwrightChromiumRevision}-darwin-arm64";
    url = "https://cdn.playwright.dev/builds/cft/${playwrightChromiumVersion}/mac-arm64/chrome-headless-shell-mac-arm64.zip";
    hash = "sha256-qWrMOreqTOFhmFBROlXIPXrM3wqNT7iJJwpelVFke6I=";
    stripRoot = false;
  };
  restore = pkgs.writeShellScriptBin "mac-config-restore" ''
    exec ${python}/bin/python3 ${./scripts}/restore_settings.py \
      --source ${./settings} --home ${lib.escapeShellArg config.home.homeDirectory} "$@"
  '';
  editors = pkgs.writeShellScriptBin "mac-config-setup-editors" ''
    exec ${python}/bin/python3 ${./scripts}/setup_editors.py \
      --source ${./settings} --home ${lib.escapeShellArg config.home.homeDirectory} "$@"
  '';
  verifyTools = pkgs.writeShellScriptBin "mac-config-verify-development-tools" ''
    exec ${python}/bin/python3 ${./scripts}/verify_development_tools.py "$@"
  '';
in
{
  home = {
    sessionVariables.CLAUDE_CODE_PACKAGE_MANAGER_AUTO_UPDATE = "1";
    sessionVariables.DOCKER_BUILDKIT = "1";
    sessionVariables.TERMINAL = "/Applications/Ghostty.app/Contents/MacOS/ghostty";
    packages = [
      editors
      restore
      verifyTools
    ];
    file = {
      ".p10k.zsh".source = ./settings/p10k.zsh;
      # Manage only these revisions, keeping other projects' cached browsers intact.
      # No global PLAYWRIGHT_BROWSERS_PATH override or browser installer is needed.
      "Library/Caches/ms-playwright/webkit-${playwrightWebkitRevision}".source = playwrightWebkit;
      "Library/Caches/ms-playwright/chromium_headless_shell-${playwrightChromiumRevision}".source =
        playwrightChromiumHeadless;
      # Keep the entry point writable for application setup (for example Docker).
      # Home Manager still updates the generated shell configuration separately.
      "./.zshrc".target = ".config/zsh/nix-zshrc";
    };
    activation.writableZshrc = lib.hm.dag.entryBetween [ "linkGeneration" ] [ "writeBoundary" ] ''
      run ${restore}/bin/mac-config-restore zshrc
    '';
    activation.kiriDockerPlugins = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      for name in docker-buildx docker-compose; do
        plugin="/Applications/Kiri.app/Contents/Resources/bin/cli-plugins/$name"
        target="''${DOCKER_CONFIG:-$HOME/.docker}/cli-plugins/$name"
        if [[ -x "$plugin" && ! -e "$target" && ! -L "$target" ]]; then
          run mkdir -p "$(dirname "$target")"
          run ln -s "$plugin" "$target"
        fi
      done
    '';
    activation.restoreSettings = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      run ${restore}/bin/mac-config-restore all --once
    '';
    # Copy only after Home Manager removes the old generation's skill links.
    activation.copyAgentSkills = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
      run ${restore}/bin/mac-config-restore agent-skills
    '';
  };

  programs.git = {
    enable = true;
    settings = builtins.fromJSON (builtins.readFile ./settings/git.json);
  };

  # Home Manager now defaults to XDG Git configuration. Adopt the existing
  # ~/.gitconfig itself so it cannot override the captured settings afterward.
  xdg.configFile."git/config".target = "${config.home.homeDirectory}/.gitconfig";

  programs.zsh = {
    enable = true;
    dotDir = config.home.homeDirectory;
    oh-my-zsh = {
      enable = true;
      plugins = [ "git" ];
    };
    # Preserve the live Oh My Zsh history behavior rather than HM's defaults.
    history = {
      size = 50000;
      save = 10000;
      append = true;
      extended = true;
      expireDuplicatesFirst = true;
    };
    plugins = [
      {
        name = "powerlevel10k";
        src = pkgs.zsh-powerlevel10k;
        file = "share/zsh-powerlevel10k/powerlevel10k.zsh-theme";
      }
    ];
    shellAliases = {
      code = "'/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code'";
      python = "python3";
      vscode = "'/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code'";
      zed = "'/Applications/Zed.app/Contents/MacOS/cli'";
    };
    # Keep inherited project tools ahead of Cargo and fallback Nix paths.
    # nix-darwin establishes the default tool order for login shells.
    envExtra = ''
      () {
        local -a inherited_path=("''${path[@]}")
        [[ ! -f "$HOME/.cargo/env" ]] || source "$HOME/.cargo/env"
        path=("''${inherited_path[@]}" "''${path[@]}" /run/current-system/sw/bin /etc/profiles/per-user/${lib.escapeShellArg host.username}/bin)
        # cargo install puts user tools here even without a Rustup env file.
        path+=("$HOME/.cargo/bin")
        path+=("$HOME/.kiri/bin")
        # Retain Docker CLI helpers installed in the user directory.
        # Keep them available to scripts as well as interactive shells.
        path+=("$HOME/.docker/bin")
        typeset -gU path
      }
      # Register Docker's completions before Oh My Zsh initializes completion.
      # Make the directory visible to noninteractive completion checks too.
      fpath+=("$HOME/.docker/completions")
      typeset -U fpath
      export FPATH
    '';
    profileExtra = ''
      # Retain the locally installed Python framework when it exists.
      if [[ -d /Library/Frameworks/Python.framework/Versions/3.12/bin ]]; then
        path+=(/Library/Frameworks/Python.framework/Versions/3.12/bin)
      fi
    '';
    initContent = lib.mkMerge [
      (lib.mkOrder 500 ''
        if [[ -r "''${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-''${(%):-%n}.zsh" ]]; then
          source "''${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-''${(%):-%n}.zsh"
        fi
      '')
      (lib.mkOrder 1500 ''
        [[ ! -f "$HOME/.p10k.zsh" ]] || source "$HOME/.p10k.zsh"
        # Add local tools without overriding an inherited development environment.
        path+=("$HOME/.local/bin")
        typeset -U path
        [[ ! -f "$HOME/.zshrc.local" ]] || source "$HOME/.zshrc.local"
      '')
    ];
  };
}
