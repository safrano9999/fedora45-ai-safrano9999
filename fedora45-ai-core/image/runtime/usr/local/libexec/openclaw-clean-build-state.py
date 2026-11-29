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
    if any(path.is_symlink() or path.is_mount() for path in removable):
        raise RuntimeError("Refusing to clean a projected OpenClaw runtime directory")
    for path in removable:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


if __name__ == "__main__":
    clean_build_state(Path("/root/.openclaw"))
