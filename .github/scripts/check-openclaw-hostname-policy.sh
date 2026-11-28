#!/usr/bin/env bash
# Source of truth: SCRIPTS/githubactions. Generated copies are overwritten.
set -euo pipefail

export OPENCLAW_ALLOWED_HOSTNAMES=trusted.example,169.254.1.2
unset OPENCLAW_WEB_FETCH_ALLOWED_HOSTNAMES
openclaw-ephemeral.py configure
openclaw config validate

python3 - <<'PY'
import json
from pathlib import Path

config = json.loads(Path('/root/.openclaw/openclaw.json').read_text())
expected = {'allowedHostnames': ['trusted.example', '169.254.1.2']}
assert config['tools']['web']['fetch']['ssrfPolicy'] == expected
assert config['browser']['ssrfPolicy'] == expected
PY

node --input-type=module - <<'JS'
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
const root = execFileSync('npm', ['root', '-g'], {encoding: 'utf8'}).trim();
const sdk = await import(pathToFileURL(`${root}/openclaw/dist/plugin-sdk/ssrf-runtime.js`));
const lookupFn = async () => [{address: '169.254.1.2', family: 4}];
for (const hostname of ['trusted.example', '169.254.1.2']) {
  const result = await sdk.resolvePinnedHostnameWithPolicy(hostname, {lookupFn});
  assert.deepEqual(result.addresses, ['169.254.1.2']);
}
await assert.rejects(sdk.resolvePinnedHostnameWithPolicy('unlisted.example', {lookupFn}), /Blocked/);
await assert.rejects(sdk.resolvePinnedHostnameWithPolicy('trusted.example', {
  lookupFn, policy: {blockedHostnames: ['trusted.example']},
}), /Domain policy/);
console.log('Shared OpenClaw hostname exceptions verified in the built image.');
JS
