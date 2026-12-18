.DEFAULT_GOAL := build

.PHONY: setup check-nix _check-nix migrate-nix build build-light install install-light clean-cache test test-nix lock

# Invoke the exact client checked by setup.sh. The monitor also needs it on PATH.
override NIX_BIN := /nix/var/nix/profiles/default/bin
override NIX_CLIENT := PATH="$(NIX_BIN):$$PATH" "$(NIX_BIN)/nix"
PROFILE ?= mac

# Install bootstrap prerequisites only; building and activation stay explicit.
setup:
	@/bin/bash scripts/setup.sh

# The only entry point allowed to convert an existing upstream installation.
migrate-nix:
	@/bin/bash scripts/setup.sh --migrate-nix

check-nix:
	@/bin/bash scripts/setup.sh --check-nix

# Routine operations need the same guard without the diagnostic report.
_check-nix:
	@/bin/bash scripts/setup.sh --check-nix-quiet
	@printf '%s\n' 'Determinate Nix ready.'

# Build as the current user, with a separate progress row per download.
# Finish independent downloads/builds even when another source has a bad hash.
build: _check-nix
	@$(NIX_CLIENT) run --no-update-lock-file .#nix-output-monitor -- \
	    build .#darwinConfigurations.$(PROFILE).system \
		--no-update-lock-file --keep-going --out-link result

# Select only the lightweight vendor app inventory.
build-light:
	@$(MAKE) build PROFILE=lightweight

install-light:
	@$(MAKE) install PROFILE=lightweight

# Use the built system's launcher, including on a laptop's first activation.
# switch also records the system generation for subsequent rollbacks.
install: build
ifneq ($(filter mac lightweight,$(PROFILE)),)
	@./result/sw/bin/android-quest-tools
endif
	@sudo ./result/sw/bin/darwin-rebuild switch --flake .#$(PROFILE) --no-update-lock-file

# Remove unreferenced store paths while preserving profiles and build roots.
clean-cache: _check-nix
	@$(NIX_CLIENT) store gc

# Explicitly refresh flake input revisions; ordinary builds keep them pinned.
lock: _check-nix
	@$(NIX_CLIENT) flake update

# Test settings migration, app installation, download progress, and tool checks.
test:
	uv run --with json5==0.13.0 python -B -m unittest discover -s tests -v

# Also validate generated Home Manager Zsh files on Apple Silicon.
test-nix: _check-nix
	@$(NIX_CLIENT) build --no-update-lock-file --no-link -L .#checks.aarch64-darwin.settings
