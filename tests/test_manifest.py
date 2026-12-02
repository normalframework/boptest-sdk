import unittest

from tools.manifest import platform_report


class ManifestPlatformTests(unittest.TestCase):
    def test_missing_images_do_not_claim_a_tested_platform(self):
        report = platform_report({"web": None, "worker": None, "provision": None, "bacnet": None})
        self.assertEqual(report["observed_local_images"], {})
        self.assertEqual(report["qualification"]["status"], "not_provided")
        self.assertIsNone(report["qualification"]["receipt"])
        self.assertNotIn("built and tested here", str(report))

    def test_observed_image_platform_is_not_a_qualification_claim(self):
        report = platform_report({
            "worker": {"os": "linux", "architecture": "amd64"},
            "bacnet": {"os": "linux", "architecture": "amd64"},
            "web": None,
        })
        self.assertEqual(report["observed_local_images"], {"linux/amd64": ["bacnet", "worker"]})
        self.assertEqual(report["qualification"]["status"], "not_provided")
        self.assertIn("unsupported", report["upstream_constraints"]["linux/arm64"])


if __name__ == "__main__":
    unittest.main()
