"""A rebuild must not change the source inventory by adding compiler outputs."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "examples/single-zone-spawn/write_manifest.py"
SPEC = importlib.util.spec_from_file_location("example_source_manifest", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SourceManifestTests(unittest.TestCase):
    def test_build_outputs_are_excluded_but_case_inputs_are_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = ["SingleZoneLab.mo", "ThermostatHysteresisCheck.mo", "check_thermostat.mos", "models/envelope.idf", "case/config.json", "case/kpis.json", "case/days.json", "case-thermostat/config.json"]
            generated = ["case/42.fmutmp/model_info.json", "case/wrapped_info.json", "case/index.html", "case/wrapped_FMU.libs", "case/wrapped.fmu", "case-thermostat/wrapped.fmu", "case-thermostat/42.fmutmp/model_info.json", "ThermostatHysteresisCheck", "ThermostatHysteresisCheck_info.json", "ThermostatHysteresisCheck_functions.c", "build/controller-check.csv", "Buildings.tar.gz", "source-manifest.json", "__pycache__/compiled.pyc"]
            for name in sources + generated:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name, encoding="utf-8")
            self.assertEqual(set(MODULE.source_hashes(root)), set(sources))


if __name__ == "__main__":
    unittest.main()
