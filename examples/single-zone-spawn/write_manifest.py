"""Write a deterministic SHA-256 manifest for the committed example sources."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "source-manifest.json"
EXCLUDED_PARTS = {"__pycache__", "Resources", "wrapped", "build"}
EXCLUDED_SUFFIXES = {".download", ".fmu", ".mat", ".log", ".tmp", ".tar.gz"}
EXCLUDED_NAMES = {"source-manifest.json"}


def excluded(path: Path, root: Path = ROOT) -> bool:
    relative = path.relative_to(root)
    return (
        # OpenModelica emits many files, including nested .fmutmp directories.
        # Only these three hand-authored case inputs are committed sources.
        (relative.parts[0] in {"case", "case-thermostat"} and
         (len(relative.parts) != 2 or relative.name not in {"config.json", "kpis.json", "days.json"}))
        or (relative.parts[0].startswith("ThermostatHysteresisCheck") and relative.suffix != ".mo")
        or
        any(part in EXCLUDED_PARTS for part in relative.parts)
        or path.name in EXCLUDED_NAMES
        or any(path.name.endswith(suffix) for suffix in EXCLUDED_SUFFIXES)
    )


def source_hashes(root: Path = ROOT) -> dict[str, str]:
    files = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or excluded(path, root):
            continue
        relative = path.relative_to(root).as_posix()
        files[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files

def main() -> None:
    files = source_hashes()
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


if __name__ == "__main__":
    main()
