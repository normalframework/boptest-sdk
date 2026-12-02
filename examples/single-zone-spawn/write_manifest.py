"""Write a deterministic SHA-256 manifest for the committed example sources."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "source-manifest.json"
EXCLUDED_PARTS = {"__pycache__", "Resources", "wrapped"}
EXCLUDED_SUFFIXES = {".download", ".fmu", ".mat", ".log", ".tmp", ".tar.gz"}
EXCLUDED_NAMES = {"source-manifest.json"}


def excluded(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    return (
        any(part in EXCLUDED_PARTS for part in relative.parts)
        or path.name in EXCLUDED_NAMES
        or any(path.name.endswith(suffix) for suffix in EXCLUDED_SUFFIXES)
    )


files = {}
for path in sorted(ROOT.rglob("*")):
    if not path.is_file() or excluded(path):
        continue
    relative = path.relative_to(ROOT).as_posix()
    files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()

manifest = {
    "schema_version": 1,
    "case": "single_zone_spawn_g36",
    "source_hashes": files,
    "source_hashes_sha256": hashlib.sha256(
        json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest(),
}
OUTPUT.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(f"Wrote {OUTPUT.name} with {len(files)} source hashes")
