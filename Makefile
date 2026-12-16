.DEFAULT_GOAL := build

.PHONY: setup check-nix migrate-nix build build-light install install-light clean-cache test test-nix lock

# Invoke the exact client checked by setup.sh. The monitor also needs it on PATH.
override NIX_BIN := /nix/var/nix/profiles/default/bin
NIX_CLIENT := PATH="$(NIX_BIN):$$PATH" "$(NIX_BIN)/nix"
PROFILE ?= mac
NIX_FEATURES := --extra-experimental-features 'nix-command flakes'

# Install bootstrap prerequisites only; building and activation stay explicit.
setup:
	/bin/bash scripts/setup.sh

# The only entry point allowed to convert an existing upstream installation.
migrate-nix:
	/bin/bash scripts/setup.sh --migrate-nix

check-nix:
	/bin/bash scripts/setup.sh --check-nix

# Build as the current user, with a separate progress row per download.
# Finish independent downloads/builds even when another source has a bad hash.
build: check-nix
	$(NIX_CLIENT) $(NIX_FEATURES) run --no-update-lock-file .#nix-output-monitor -- \
	    build .#darwinConfigurations.$(PROFILE).system \
		$(NIX_FEATURES) --no-update-lock-file --keep-going --out-link result

# Select only the lightweight vendor app inventory.
build-light:
	$(MAKE) build PROFILE=lightweight

install-light:
	$(MAKE) install PROFILE=lightweight

# Use the built system's launcher, including on a laptop's first activation.
# switch also records the system generation for subsequent rollbacks.
install: build
	sudo ./result/sw/bin/darwin-rebuild switch --flake .#$(PROFILE) --no-update-lock-file

# Remove unreferenced store paths while preserving profiles and build roots.
clean-cache: check-nix
	$(NIX_CLIENT) $(NIX_FEATURES) store gc

# Explicitly refresh flake input revisions; ordinary builds keep them pinned.
lock: check-nix
	$(NIX_CLIENT) $(NIX_FEATURES) flake update

# Test settings migration, app installation, download progress, and tool checks.
test:
	uv run --with json5==0.13.0 python -B -m unittest discover -s tests -v

# Also validate generated Home Manager Zsh files on Apple Silicon.
test-nix: check-nix
	$(NIX_CLIENT) $(NIX_FEATURES) build --no-update-lock-file --no-link -L .#checks.aarch64-darwin.settings
