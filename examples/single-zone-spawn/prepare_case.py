"""Prepare case resources; optionally package them into newly compiled FMUs."""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
VARIANTS = {
    "g36": {"directory": "case", "name": "single_zone_spawn_g36"},
    "thermostat": {"directory": "case-thermostat", "name": "single_zone_spawn_thermostat"},
}
KPIS = {
    "AirZoneTemperature[1]": ["TZon_y"],
    "GasPower": ["PGas_y"],
    "ElectricPower": ["PEle_y"],
}
DAYS = {
    "peak_heat_day": 15,
    "peak_cool_day": 196,
    "typical_heat_day": 45,
    "typical_cool_day": 196,
    "mix_day": 100,
}
REPLACED_RESOURCES = {
    "resources/config.json",
    "resources/kpis.json",
    "resources/days.json",
    "resources/data.csv",
}


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def prepare_data(resources: Path) -> None:
    resources.mkdir(parents=True, exist_ok=True)
    with (ROOT / "models/weather.epw").open(newline="", encoding="utf-8") as stream:
        lines = list(csv.reader(stream))[8:]
    if len(lines) != 8760:
        raise RuntimeError("Expected a non-leap 8760-hour EPW")
    header = [
        "time", "TDryBul", "TDewPoi", "relHum", "pAtm", "HGloHor", "HDirNor", "HDifHor", "winSpe", "winDir",
        "LowerSetp[1]", "UpperSetp[1]", "UpperCO2[1]", "Occupancy[1]",
        "PriceElectricPowerConstant", "PriceElectricPowerDynamic", "PriceElectricPowerHighlyDynamic", "PriceGasPower",
        "EmissionsElectricPower", "EmissionsGasPower",
    ]
    with (resources / "data.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        for i in range(8761):
            row = lines[min(i, 8759)]
            writer.writerow([
                i * 3600, float(row[6]) + 273.15, float(row[7]) + 273.15, float(row[8]) / 100, float(row[9]),
                float(row[13]), float(row[14]), float(row[15]), float(row[21]), math.radians(float(row[20])),
                293.15, 299.15, 1000, 0, 0.15, 0.15, 0.15, 0.05, 0.4, 0.2,
            ])


def package_fmu(case: Path) -> bool:
    fmu = case / "wrapped.fmu"
    if not fmu.exists():
        return False
    replacement = case / "wrapped.packaging.tmp"
    try:
        with zipfile.ZipFile(fmu) as original, zipfile.ZipFile(replacement, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in original.infolist():
                if item.filename not in REPLACED_RESOURCES:
                    archive.writestr(item, original.read(item))
            for name in ("config.json", "kpis.json", "days.json"):
                archive.write(case / name, "resources/" + name)
            archive.write(case / "Resources/data.csv", "resources/data.csv")
        replacement.replace(fmu)
    finally:
        replacement.unlink(missing_ok=True)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=("g36", "thermostat", "all"), default="all")
    parser.add_argument("--package", action="store_true", help="replace resources in the selected compiled FMU(s)")
    args = parser.parse_args()
    variants = VARIANTS if args.variant == "all" else {args.variant: VARIANTS[args.variant]}
    for variant, spec in variants.items():
        case = ROOT / spec["directory"]
        case.mkdir(exist_ok=True)
        write_json(case / "config.json", {
            "name": spec["name"], "area": 15.24 ** 2, "start_time": 0, "warmup_period": 0, "step": 60,
        })
        write_json(case / "kpis.json", KPIS)
        write_json(case / "days.json", DAYS)
        prepare_data(case / "Resources")
        if args.package:
            if not package_fmu(case):
                raise FileNotFoundError(f"Compile {variant} FMU before packaging: {case / 'wrapped.fmu'}")
            print(f"{variant}: resources packaged into {spec['directory']}/wrapped.fmu")
        else:
            print(f"{variant}: resources prepared; pass --package after compiling to package the FMU")


if __name__ == "__main__":
    main()
