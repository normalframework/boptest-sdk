"""Stage only the two reviewed single-zone FMUs for upstream BOPTEST provisioning."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import tempfile


CASES = {
    "single_zone_spawn_g36": Path("case/wrapped.fmu"),
    "single_zone_spawn_thermostat": Path("case-thermostat/wrapped.fmu"),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _source_inventory(root: Path, destination: Path) -> set[Path]:
    ignored = destination.resolve()
    found = set()
    for candidate in root.rglob("*.fmu"):
        resolved = candidate.resolve()
        if _inside(resolved, ignored) or ".git" in candidate.parts:
            continue
        found.add(resolved)
    return found


def _validate_stage(destination: Path, expected_hashes: dict[str, str]) -> None:
    expected_files = {
        Path(case_id) / "models" / "wrapped.fmu"
        for case_id in CASES
    }
    actual_files = {path.relative_to(destination) for path in destination.rglob("*") if path.is_file()}
    if actual_files != expected_files:
        raise ValueError("staged directory must contain exactly the two selected FMUs")
    for case_id, digest in expected_hashes.items():
        staged = destination / case_id / "models" / "wrapped.fmu"
        if sha256(staged) != digest:
            raise ValueError("existing staged FMU hash does not match the selected source")


def stage_cases(root: Path, destination: Path) -> dict[str, str]:
    root = root.resolve()
    destination = destination.resolve()
    sources = {case_id: root / relative for case_id, relative in CASES.items()}
    expected_sources = {path.resolve() for path in sources.values()}
    if _source_inventory(root, destination) != expected_sources:
        raise ValueError("expected exactly the two selected source FMUs; found a missing or unexpected FMU")
    for path in sources.values():
        if path.is_symlink() or not path.is_file():
            raise ValueError("a selected source FMU is missing or is not a regular file")
    hashes = {case_id: sha256(path) for case_id, path in sources.items()}

    if destination.exists():
        _validate_stage(destination, hashes)
        return hashes

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".single-zone-cases-", dir=destination.parent) as temp_name:
        temp = Path(temp_name)
        for case_id, source in sources.items():
            target = temp / case_id / "models" / "wrapped.fmu"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            if sha256(target) != hashes[case_id]:
                raise RuntimeError("staged FMU hash changed while copying")
        try:
            temp.rename(destination)
        except FileExistsError:
            raise ValueError("staging destination appeared during copy; nothing was overwritten") from None
    _validate_stage(destination, hashes)
    return hashes


def default_paths(script_file: str | Path = __file__) -> tuple[Path, Path]:
    script = Path(script_file).resolve()
    return script.parents[1], script.parents[3] / "out" / "single-zone-cases"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    root, destination = default_paths()
    for case_id, digest in stage_cases(root, destination).items():
        print(f"{case_id} {digest}")


if __name__ == "__main__":
    main()
