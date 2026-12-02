"""Configuration-only preflight: no simulator, BACnet, or station access."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("preflight", Path(__file__).parents[1] / "tools" / "site_model_preflight.py")
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)

class SitePreflight(unittest.TestCase):
    def fixture(self, root, count, duplicate=False):
        layout = {"preset_id": "synthetic", "building": {"floors": 1, "footprint_length_m": 10, "footprint_width_m": 10, "floor_to_floor_m": 3, "total_area_m2": 100}, "ahus": [{"id": "ahu_1", "vavs": [{"id": "box_1" if duplicate else "box_%d" % i, "zone": "zone_%d" % i} for i in range(count)]}]}
        values = [layout, {"preset_id": "synthetic"}, {"model_id": "synthetic", "energyplus_version": "26.1", "timesteps_per_hour": 60}]
        paths = [root / name for name in ("layout.json", "design.json", "bundle.json")]
        for path, value in zip(paths, values):
            path.write_text(json.dumps(value))
        return paths

    def test_two_topologies_and_source_hashes_without_source_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for count in (2, 7):
                paths = self.fixture(Path(tmp), count)
                result = preflight.inventory(*paths)
                self.assertEqual(result["terminals"], count)
                self.assertEqual(result["air_handlers"], 1)
                self.assertEqual(len(result["input_artifacts"][0]["sha256"]), 64)
                self.assertTrue(result["custom_boptest"].startswith("NOT_BUILT"))

    def test_duplicate_equipment_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "unique"):
                preflight.inventory(*self.fixture(Path(tmp), 2, True))

    def test_mismatched_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = self.fixture(Path(tmp), 2)
            paths[2].write_text('{"model_id": "different"}')
            with self.assertRaisesRegex(ValueError, "same preset"):
                preflight.inventory(*paths)
