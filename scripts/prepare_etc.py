"""Preserve selected unmanaged files before nix-darwin checks /etc."""

import argparse
import os
import stat
import sys
import tempfile
from pathlib import Path

CUSTOM_CONF = "nix/nix.custom.conf"


def prepare(relative, etc=Path("/etc")):
    if relative not in ("bashrc", CUSTOM_CONF):
        raise ValueError("Unsupported /etc file")
    path = etc / relative
    if path.parent != etc and path.parent.is_symlink():
        raise RuntimeError(f"Refusing symlinked directory: {path.parent}")
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return
    if stat.S_ISLNK(mode):
        if os.readlink(path) == str(etc / "static" / relative):
            return
        raise RuntimeError(f"Refusing unrelated symlink: {path}")
    if not stat.S_ISREG(mode):
        raise RuntimeError(f"Refusing non-regular file: {path}")

    if relative == CUSTOM_CONF:
        # Treat every directive (including optional includes) as significant.
        # Never copy local settings into the store or print them in the log.
        with path.open(encoding="utf-8", errors="surrogateescape") as source:
            for line in source:
                if line.strip(" \t\n") and not line.lstrip(" \t").startswith("#"):
                    raise RuntimeError(
                        f"{path} contains settings. Left it in place. "
                        "Review it privately and follow the nix.custom.conf "
                        "recovery steps in README.md before retrying."
                    )

    # A private, unique directory preserves existing backups and keeps the
    # atomic rename on the same filesystem. Failure leaves the original intact.
    directory = Path(
        tempfile.mkdtemp(prefix=f"{path.name}.before-nix-darwin.", dir=path.parent)
    )
    backup = directory / path.name
    try:
        path.rename(backup)
    except OSError:
        directory.rmdir()
        raise
    print(f"Preserved {path} at {backup}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", choices=("bashrc", CUSTOM_CONF))
    try:
        prepare(parser.parse_args().file)
    except (OSError, RuntimeError) as error:
        print(f"Preparing /etc failed: {error}", file=sys.stderr)
        sys.exit(1)
