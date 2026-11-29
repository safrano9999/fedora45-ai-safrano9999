#!/usr/bin/env python3
"""Remove generated OpenClaw instance data at the end of an image build."""

from pathlib import Path
import shutil


def clean_build_state(root: Path) -> None:
    # Preserve installed code and workspace templates, never an instance identity.
    retained = {"npm", "extensions", "skills", "skill-workshop"}
    children = list(root.iterdir()) if root.exists() else []
    removable = [path for path in children
                 if path.name not in retained and not path.name.startswith("workspace")]
    # The GitHub preflight can supply an empty client mount. Never touch a
    # populated runtime mount, or any projected state directory.
    empty_client_mount = root / "client"
    if empty_client_mount.is_mount() and not any(empty_client_mount.iterdir()):
        removable.remove(empty_client_mount)
    if any(path.is_symlink() or path.is_mount() for path in removable):
        raise RuntimeError("Refusing to clean a projected OpenClaw runtime directory")
    for path in removable:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    # A named volume copies these permissions on its first mount. OpenClaw
    # requires a real 0700 client directory and rejects a symlink here.
    (root / "client").mkdir(mode=0o700, exist_ok=True)
    (root / "client").chmod(0o700)


if __name__ == "__main__":
    clean_build_state(Path("/root/.openclaw"))
