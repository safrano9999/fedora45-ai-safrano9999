#!/usr/bin/env python3
# Source of truth: SCRIPTS/githubactions. Generated copies are overwritten.
"""Test a fresh OpenClaw instance and container replacement on GitHub runners."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import uuid


def run(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, **kwargs)


def main():
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("Container integration tests must run on GitHub Actions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--ephemeral", type=Path)
    args = parser.parse_args()
    repo = Path.cwd()
    scripts = Path(__file__).resolve().parent
    template = repo / "fedora45-ai-core/fedora45-ai-core.config.conf_example"
    entries = [line.removeprefix("#named-volume: ").split()
               for line in template.read_text().splitlines()
               if line.startswith("#named-volume: /named_volumes/OPENCLAW ")]
    targets = {entry[2] for entry in entries}
    assert "/root/.openclaw/client" in targets
    assert "/root/.openclaw/openclaw.json" not in targets
    plan = ";".join("|".join(entry) for entry in entries)
    volume = "openclaw-persistence-" + uuid.uuid4().hex
    run("docker", "volume", "create", volume, stdout=subprocess.DEVNULL)
    worker = scripts / "openclaw-persistence-worker.py"
    try:
        for generation in (1, 2):
            command = ["docker", "run", "--rm", "-i", "--pull=never",
                       "--mount", f"type=volume,source={volume},target=/named_volumes/OPENCLAW",
                       "-e", f"NAMED_VOLUME_LINKS={plan}",
                       "-e", f"TEST_GENERATION={generation}",
                       "--entrypoint", "python3"]
            if args.ephemeral:
                command += ["--mount", f"type=bind,source={args.ephemeral.resolve()}/openclaw_ephemeral,target=/usr/local/lib/openclaw-ephemeral/openclaw_ephemeral,readonly",
                            "--mount", f"type=bind,source={repo}/fedora45-ai-core/image/runtime/usr/local/libexec/openclaw-clean-build-state.py,target=/test-clean-build-state.py,readonly",
                            "-e", "TEST_PREFLIGHT=1"]
            run(*command, args.image, "-", input=worker.read_text())
    finally:
        run("docker", "volume", "rm", volume, stdout=subprocess.DEVNULL)
    print("Fresh start and container replacement passed; config remains ephemeral.")


if __name__ == "__main__":
    main()
