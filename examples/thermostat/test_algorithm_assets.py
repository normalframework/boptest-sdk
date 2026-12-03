"""Verify read-only algorithm views describe the committed model sources."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "algorithm-assets"


class AlgorithmAssetsTests(unittest.TestCase):
    def test_local_sources_match_model_inputs(self):
        sources = json.loads((ASSETS / "sources.json").read_text(encoding="utf-8"))
        for name in ("SingleZoneLab.mo", "WrappedSingleZone.mo", "ThermostatHysteresis.mo"):
            self.assertEqual(sources[name], (ROOT.parent / "single-zone-spawn" / name).read_text(encoding="utf-8"))

    def test_pinned_source_and_diagram_identities(self):
        sources = json.loads((ASSETS / "sources.json").read_text(encoding="utf-8"))
        provenance = json.loads((ASSETS / "provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(provenance["buildings_version"], "9.1.1")
        self.assertEqual(provenance["archive_sha256"], "8e8047886fc14bde958bc1874fac6c9a9685e41ce12f1572f3a7669439c3c8b5")
        for name, source in sources.items():
            self.assertEqual(hashlib.sha256(source.encode()).hexdigest(), provenance["source_sha256"][name])
        self.assertEqual(hashlib.sha256((ASSETS / "g36-control-loops.png").read_bytes()).hexdigest(), provenance["diagram_sha256"])
        self.assertTrue((ASSETS / "Buildings-legal.html").is_file())


if __name__ == "__main__":
    unittest.main()
