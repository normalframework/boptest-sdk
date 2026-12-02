"""Inventory a configured site-model preset and the custom-model compiler gate. No simulation or writes to sources."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil


def load(path):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")), {"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def inventory(layout_path, design_path, bundle_path):
    layout, la = load(layout_path)
    design, de = load(design_path)
    bundle, bu = load(bundle_path)
    ahus = layout.get("ahus", [])
    terminals = [v for ahu in ahus for v in ahu.get("vavs", [])]
    ids = [a["id"] for a in ahus] + [v["id"] for v in terminals]
    if not ahus or not terminals or len(ids) != len(set(ids)):
        raise ValueError("unique air handlers and terminals are required")
    building = layout["building"]
    for key in ("floors", "footprint_length_m", "footprint_width_m", "floor_to_floor_m", "total_area_m2"):
        value = building[key]
        if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError("invalid building dimension: " + key)
    if bundle.get("model_id") != layout.get("preset_id") or design.get("preset_id") != layout.get("preset_id"):
        raise ValueError("layout, design and bundle must identify the same preset")
    compilers = {name: shutil.which(name) for name in ("dymola", "omc", "jm_ipython.sh")}
    return {"schema": "nf-site-model-preflight/1", "preset_id": layout["preset_id"],
            "building": building, "air_handlers": len(ahus), "terminals": len(terminals),
            "zone_ids": [v["zone"] for v in terminals], "climate": layout.get("climate"),
            "native_energyplus": bundle.get("energyplus_version"),
            "native_timesteps_per_hour": bundle.get("timesteps_per_hour"),
            "input_artifacts": [la, de, bu], "compiler_executables_on_this_host": compilers,
            "field_qualification": "NOT_ESTABLISHED: configured preset values are not measured site evidence",
            "custom_boptest": "NOT_BUILT: requires supported model sources, compiler and successful qualification",
            "compiler_note": "An executable alone is not a compatible exporter or license qualification; runtime FMUs are not compilers."}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--layout", required=True)
    ap.add_argument("--design", required=True)
    ap.add_argument("--native-bundle", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    result = inventory(args.layout, args.design, args.native_bundle)
    Path(args.out).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"air_handlers": result["air_handlers"], "terminals": result["terminals"],
                      "custom_boptest": result["custom_boptest"], "out": args.out}))


if __name__ == "__main__":
    main()
