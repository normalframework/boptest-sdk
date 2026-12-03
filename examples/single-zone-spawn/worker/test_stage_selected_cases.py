from pathlib import Path
import tempfile
import unittest

from stage_selected_cases import CASES, default_paths, stage_cases


class StageSelectedCasesTests(unittest.TestCase):
    def test_default_output_is_under_sdk_root_out(self):
        _root, destination = default_paths()
        self.assertEqual(destination.parent.name, "out")
        self.assertEqual(destination.name, "single-zone-cases")

    def make_source(self, root: Path) -> dict[str, bytes]:
        contents = {}
        for index, (case_id, relative) in enumerate(CASES.items(), start=1):
            source = root / relative
            source.parent.mkdir(parents=True, exist_ok=True)
            contents[case_id] = f"test-fmu-{index}".encode()
            source.write_bytes(contents[case_id])
        return contents

    def test_stages_exact_two_ids_and_hashes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contents = self.make_source(root)
            destination = root / "out" / "single-zone-cases"
            hashes = stage_cases(root, destination)
            self.assertEqual(set(hashes), set(CASES))
            for case_id, data in contents.items():
                staged = destination / case_id / "models" / "wrapped.fmu"
                self.assertEqual(staged.read_bytes(), data)
            self.assertEqual(stage_cases(root, destination), hashes)

    def test_rejects_unexpected_third_source_fmu_without_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_source(root)
            extra = root / "case-extra" / "models" / "extra.fmu"
            extra.parent.mkdir(parents=True)
            extra.write_bytes(b"unexpected")
            destination = root / "out" / "single-zone-cases"
            with self.assertRaisesRegex(ValueError, "missing or unexpected FMU"):
                stage_cases(root, destination)
            self.assertFalse(destination.exists())

    def test_refuses_to_overwrite_invalid_existing_stage(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_source(root)
            destination = root / "out" / "single-zone-cases"
            unexpected = destination / "other" / "models" / "wrapped.fmu"
            unexpected.parent.mkdir(parents=True)
            unexpected.write_bytes(b"preserve")
            with self.assertRaisesRegex(ValueError, "exactly the two selected FMUs"):
                stage_cases(root, destination)
            self.assertEqual(unexpected.read_bytes(), b"preserve")


if __name__ == "__main__":
    unittest.main()
