#!/usr/bin/env python3
"""Support configured TTS provider order in the pinned OpenClaw runtime."""
import subprocess
from pathlib import Path

root = Path(subprocess.check_output(["npm", "root", "-g"], text=True).strip())
dist = root / "openclaw" / "dist"
old_forms = (
    "return [...providers ?? registry.listSpeechProviders(cfg)].toSorted(compareSpeechProviderOrder);",
    "return (providers ?? registry.listSpeechProviders(cfg)).toSorted(compareSpeechProviderOrder);",
)
new = """// Safrano: optional tts.providers.<id>.fallbackOrder, lower values first.
\tconst order = (provider) => {
\t\tconst value = cfg?.tts?.providers?.[provider.id]?.fallbackOrder;
\t\treturn typeof value === "number" && Number.isFinite(value) ? value : Number.MAX_SAFE_INTEGER;
\t};
\treturn [...providers ?? registry.listSpeechProviders(cfg)].toSorted((a, b) =>
\t\torder(a) - order(b) || compareSpeechProviderOrder(a, b));"""
# OpenClaw 2026.11.10 minifies the parameter names as well as whitespace.
# Match the complete function so the directive parser's independent sort is untouched.
minified = (
    "function sortSpeechProvidersForAutoSelection(e,t,n=defaultProviderRegistry)"
    "{return(t??n.listSpeechProviders(e)).toSorted(compareSpeechProviderOrder)}"
)
expanded = "function sortSpeechProvidersForAutoSelection(cfg, providers, registry=defaultProviderRegistry) {\n" + new + "\n}"
patched = 0
for path in dist.glob("*.mjs"):
    source = path.read_text()
    if new in source:
        patched += 1
    elif minified in source:
        if source.count(minified) != 1:
            raise SystemExit(f"Ambiguous OpenClaw TTS provider-order function in {path.name}")
        path.write_text(source.replace(minified, expanded))
        patched += 1
    else:
        for old in old_forms:
            if old in source:
                assert source.count(old) == 1, path
                path.write_text(source.replace(old, new))
                patched += 1
if patched != 1:
    raise SystemExit(f"Expected one OpenClaw TTS provider-order module, found {patched}")
print("OpenClaw: configured TTS fallback order enabled")
