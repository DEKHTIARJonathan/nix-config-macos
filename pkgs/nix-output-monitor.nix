{ nix-output-monitor }:
# nom 2.2.0 rejects Determinate's named activities and metadata results.
# Replay the monitor tests without these hunks when updating nixpkgs.
# Keep inbound copies in the live table without printing each path twice.
nix-output-monitor.overrideAttrs (old: {
  # Fail on changed parser context instead of guessing where to insert cases.
  patchFlags = (old.patchFlags or [ "-p1" ]) ++ [ "--fuzz=0" ];
  patches = (old.patches or [ ]) ++ [ ./patches/nix-output-monitor-determinate.patch ];
})
