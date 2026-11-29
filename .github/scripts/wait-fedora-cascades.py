#!/usr/bin/env python3
# Source of truth: SCRIPTS/githubactions. Generated copies are overwritten.
"""Gate manifest publication on the requested native architecture builds."""

import json
import os
import subprocess
import time

tag = os.environ["SOURCE_TAG"]
expected = {
    "fedora45-ai-core image", "fedora45-ai-base image",
    "fedora45-ai-kachelmann image", "fedora45-ai-safrano9999 image",
    "fedora45-ai-safrano9999-full image", "fedora45-ai ARM64 cascade",
}
deadline = time.monotonic() + 5 * 60 * 60
while time.monotonic() < deadline:
    runs = json.loads(subprocess.check_output([
        "gh", "run", "list", "--repo", os.environ["GITHUB_REPOSITORY"],
        "--limit", "100", "--event", "workflow_dispatch", "--json",
        "workflowName,displayTitle,status,conclusion,url",
    ], text=True))
    selected = {}
    for run in runs:
        if (f"[monitor:release-{tag}:" in run["displayTitle"]
                or run["displayTitle"] == f"fedora45-ai ARM64 cascade [release:{tag}]"):
            selected.setdefault(run["workflowName"], run)
    for name, run in selected.items():
        if run["status"] == "completed" and run["conclusion"] != "success":
            raise SystemExit(f"Build failed: {name}: {run['url']}")
    completed = {name for name, run in selected.items() if run["conclusion"] == "success"}
    if expected <= completed:
        print(f"Both architecture cascades passed for {tag}.")
        break
    print(f"Waiting for {tag}: {len(expected & completed)}/{len(expected)} workflows passed.", flush=True)
    time.sleep(60)
else:
    raise SystemExit("Timed out waiting for verified architecture cascades")
