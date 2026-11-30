#!/usr/bin/env python3
# Source of truth: SCRIPTS/githubactions. Generated copies are overwritten.
"""Exercise native plugin loading, credentials and readiness in one container."""

import http.server
import json
import os
from pathlib import Path
import runpy
import sqlite3
import sys
import subprocess
import threading
import time
import urllib.request
from unittest.mock import patch


def run(*command):
    return subprocess.run(command, check=True, text=True, capture_output=True, timeout=240)


root = Path("/root/.openclaw")
if os.environ.get("TEST_PREFLIGHT") == "1":
    if os.environ["TEST_GENERATION"] == "1":
        run("python3", "/test-clean-build-state.py")
    else:
        # Remove only the old image's state; retain the mounted test credentials.
        import shutil
        for child in root.iterdir():
            if child.name not in {"npm", "extensions", "client", "skills", "skill-workshop"} and not child.name.startswith("workspace"):
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
# Packaged checks must find a clean image without running the cleanup themselves.
for name in ("state", "agents", "openclaw.json"):
    assert not (root / name).exists(), f"Image contains instance data: {name}"
run("persistainer")
assert (root / "state").is_symlink() and (root / "client").is_mount()
assert not (root / "client").is_symlink()
assert not (root / "openclaw.json").exists()


models = ["model-a", "model-b"]
webhook_received = threading.Event()


class Provider(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        print(f"Fixture GET {self.path}", flush=True)
        body = json.dumps({"object": "list", "data": [
            {"id": model_id, "object": "model", "context_length": 16384} for model_id in models
        ]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/webhook":
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"delivered":true}')
        webhook_received.set()

    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 19444), Provider)
threading.Thread(target=server.serve_forever, daemon=True).start()
generation = int(os.environ["TEST_GENERATION"])
model = "model-a" if generation == 1 else "model-b"
os.environ.update({
    "LITELLM_FREE_PROVIDER": "fixture", "WEBHOOK_URL": "http://127.0.0.1:19444/webhook",
    "OPENAI_V1_PROVIDER": "fixture", "OPENAI_V1_URL": "http://127.0.0.1:19444/v1",
    "OPENAI_V1_KEY": "fixture-key", "OPENAI_V1_API_KEY_ALIAS": "FIXTURE_API_KEY",
    "OPENCLAW_DEFAULT_PROVIDER": "fixture", "OPENCLAW_DEFAULT_LLM": model,
    "OPENCLAW_MODEL": f"fixture/{model}", "OPENCLAW_NOTE_FULL_MODE": "0",
    "OPENCLAW_GATEWAY_TOKEN": "fixture-gateway-token",
    "OPENCLAW_ALLOWED_HOSTNAMES": "127.0.0.1,localhost",
    "OPENCLAW_CONTROL_UI_ALLOWED_ORIGINS": "http://127.0.0.1:18789",
    "OPENCLAW_HEARTBEAT_AUTOMATIONS": "1", "OPENCLAW_DISABLE_BONJOUR": "1",
})
gateway = None
log = Path("/tmp/openclaw-persistence-gateway.log")
try:
    print(run("openclaw-ephemeral.py", "configure").stdout, flush=True)
    run("openclaw", "config", "validate")
    config = json.loads((root / "openclaw.json").read_text())
    assert config["agents"]["defaults"]["model"]["primary"] == f"fixture/{model}"
    assert "installs" not in config["plugins"]
    for plugin in ("codex", "brave", "mai-transcribe", "speaches", "openclaw-mcp-server-bridge"):
        payload = json.loads(run("openclaw", "plugins", "inspect", plugin, "--json").stdout)
        assert payload["plugin"]["enabled"] and payload["plugin"]["status"] == "loaded", payload
        if plugin == "codex":
            assert payload["plugin"]["origin"] in ("global", "bundled"), payload
    with log.open("w") as output:
        gateway = subprocess.Popen(["openclaw", "gateway", "run", "--bind", "lan", "--port", "18789", "--auth", "token"], stdout=output, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 180
    while True:
        if gateway.poll() is not None:
            raise RuntimeError("Gateway exited before readiness")
        try:
            with urllib.request.urlopen("http://127.0.0.1:18789/ready", timeout=2) as response:
                if response.status == 200:
                    break
        except OSError:
            pass
        if time.monotonic() >= deadline:
            raise TimeoutError("Gateway did not become ready")
        time.sleep(1)
    if generation == 1 and os.environ.get("TEST_PREFLIGHT") != "1":
        assert config["gateway"]["reload"]["mode"] == "off"
        original = (root / "openclaw.json").read_bytes()
        ops = root / "extensions/openclaw-mcp-server-bridge/extensions/litellm-free/lib/ops"
        sys.path.insert(0, str(ops))
        client = runpy.run_path(str(ops / "openclaw"), run_name="catalog_fixture")
        common = client["common"]
        # The integration container launches its Gateway directly, without systemd.
        with patch.object(common, "running", side_effect=lambda _: gateway.poll() is None):
            for current in (["model-a", "model-b"], ["model-a", "model-c"]):
                models[:] = current
                try:
                    report = common.run_single("openclaw", dict(os.environ), None, client["update_runtime"])
                except common.RefreshError:
                    for view in ("all", "default", "provider-config"):
                        query = {"provider": "fixture", "view": view, "includeDetails": True}
                        check = subprocess.run(["openclaw", "gateway", "call", "models.list", "--params",
                                                json.dumps(query), "--json"], capture_output=True, text=True)
                        print(f"Fixture view {view}: {check.stdout[:3200]} {check.stderr[-500:]}", flush=True)
                    raise
                assert report["runtime"] == "gateway_catalog_verified", report
                assert gateway.poll() is None and (root / "openclaw.json").read_bytes() == original
        run("openclaw", "cron", "add", "--at", "30s", "--name", "catalog-webhook-check",
            "--agent", "main", "--session", "isolated", "--command-argv",
            json.dumps(["/usr/local/bin/openclaw-ephemeral.py", "webhook", "--webhook", "WEBHOOK_URL"]),
            "--no-deliver", "--json")
        assert webhook_received.wait(100), "Scheduled webhook did not reach the local fixture"
        assert gateway.poll() is None
        print("Live catalog addition, removal and scheduled webhook passed.", flush=True)
    gateway.terminate()
    gateway.wait(timeout=30)
    gateway = None
    state = root / "state/openclaw.sqlite"
    client = root / "client/credentials.sqlite"
    assert client.stat().st_size > 0
    with sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True) as database:
        assert database.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    with sqlite3.connect(client.resolve().as_uri() + "?mode=ro", uri=True) as database:
        assert database.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    identity = {"state_inode": state.stat().st_ino, "client_inode": client.stat().st_ino}
    sentinel = root / "workspace/persistence-test.json"
    if generation == 1:
        sentinel.write_text(json.dumps(identity))
    else:
        assert json.loads(sentinel.read_text()) == identity
    print(f"Container {generation}: gateway ready, native plugins loaded, credentials retained.", flush=True)
except subprocess.CalledProcessError as exc:
    print(exc.stdout or "")
    print(exc.stderr or "")
    raise
finally:
    if gateway is not None:
        gateway.terminate()
        gateway.wait(timeout=30)
    if log.exists():
        print(log.read_text()[-16000:])
    server.shutdown()
