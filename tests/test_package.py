"""Smoke tests for the standalone organize-harness package."""

from __future__ import annotations

import py_compile
import tempfile
import unittest
from pathlib import Path

from organize_harness import (
    CUSTOM_HARNESS_TEMPLATE,
    HARNESS_API_VERSION,
    MAX_REPLY_CHARS,
    SYSTEM_PROMPT,
    RiskAssessment,
    assess_rule_risk,
    extract_refusal,
    generation_safety_errors,
    sanitize_and_validate_rule,
)

ROOT = Path(__file__).resolve().parent.parent


class PackageContractTest(unittest.TestCase):
    def test_public_api_is_available(self) -> None:
        self.assertEqual(HARNESS_API_VERSION, 1)
        self.assertIn("GENERATION SAFETY POLICY", SYSTEM_PROMPT)
        self.assertGreaterEqual(MAX_REPLY_CHARS, 1000)
        self.assertIsNone(extract_refusal("name: x"))

    def test_generated_template_compiles_and_loads_as_custom_harness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "custom_harness.py"
            path.write_text(CUSTOM_HARNESS_TEMPLATE, encoding="utf-8")
            py_compile.compile(str(path), doraise=True)
            self.assertIn("HARNESS_API_VERSION", path.read_text(encoding="utf-8"))
            self.assertIn("SYSTEM_PROMPT", path.read_text(encoding="utf-8"))
        self.assertTrue((ROOT / "examples" / "custom_harness.py").is_file())

    def test_example_matches_template(self) -> None:
        example = (ROOT / "examples" / "custom_harness.py").read_text(encoding="utf-8")
        self.assertEqual(example, CUSTOM_HARNESS_TEMPLATE)


if __name__ == "__main__":
    unittest.main()
