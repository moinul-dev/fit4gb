"""Fit4GB test suite (stdlib unittest, no dependencies)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fit4gb.badge import make_badge
from fit4gb.core import format_bytes, parse_budget, run_check
from fit4gb.doctor import scan

PY = sys.executable
EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


class TestBudgetParsing(unittest.TestCase):
    def test_units(self):
        self.assertEqual(parse_budget("512MB"), 512 * 1024 ** 2)
        self.assertEqual(parse_budget("2GB"), 2 * 1024 ** 3)
        self.assertEqual(parse_budget("4GiB"), 4 * 1024 ** 3)
        self.assertEqual(parse_budget("1.5GB"), int(1.5 * 1024 ** 3))
        self.assertEqual(parse_budget(" 256 mb "), 256 * 1024 ** 2)

    def test_plain_bytes(self):
        self.assertEqual(parse_budget("1048576"), 1048576)
        self.assertEqual(parse_budget(2048), 2048)

    def test_invalid(self):
        for bad in ("", "abc", "4XB", "-1GB", "0MB"):
            with self.assertRaises(ValueError, msg=bad):
                parse_budget(bad)

    def test_format(self):
        self.assertEqual(format_bytes(512 * 1024 ** 2), "512 MB")
        self.assertEqual(format_bytes(4 * 1024 ** 3), "4.00 GB")


class TestBadge(unittest.TestCase):
    def test_pass_badge_green_with_check(self):
        svg = make_badge(parse_budget("1.8GB"), parse_budget("4GB"))
        self.assertIn("Fit4GB ✓", svg)
        self.assertIn("1.80 GB / 4.00 GB", svg)
        self.assertIn("#4c1", svg)

    def test_fail_badge_red(self):
        svg = make_badge(parse_budget("6GB"), parse_budget("4GB"))
        self.assertIn("✗", svg)
        self.assertIn("#e05d44", svg)

    def test_xml_escaping(self):
        svg = make_badge(1024, 2048, label='<script>&"x"')
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;", svg)
        self.assertIn("&amp;", svg)


class TestDoctor(unittest.TestCase):
    def test_detects_electron_and_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "package.json"), "w") as fh:
                json.dump({"dependencies": {"electron": "^30.0.0"}}, fh)
            # 2 MB dummy model file (over the 1 MB reporting floor)
            with open(os.path.join(tmp, "model.gguf"), "wb") as fh:
                fh.write(b"\0" * 2 * 1024 * 1024)
            with open(os.path.join(tmp, "requirements.txt"), "w") as fh:
                fh.write("torch==2.0\nrequests\n")
            result = scan(tmp)
        titles = " ".join(f["title"] for f in result["findings"])
        self.assertIn("Electron", titles)
        self.assertIn("model.gguf", titles)
        self.assertIn("torch", titles)
        self.assertEqual(result["risk"], "high")
        for f in result["findings"]:
            self.assertTrue(f["suggestion"])

    def test_clean_folder_low_risk(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "app.py"), "w") as fh:
                fh.write("print('hi')\n")
            result = scan(tmp)
        self.assertEqual(result["risk"], "low")
        self.assertEqual(result["findings"], [])


class TestCheck(unittest.TestCase):
    def test_light_command_passes(self):
        result = run_check(
            [PY, os.path.join(EXAMPLES, "light_demo.py")],
            parse_budget("512MB"), timeout=30)
        self.assertEqual(result.status, "pass", result.to_dict())
        self.assertEqual(result.cli_exit_code, 0)
        self.assertGreater(result.peak_bytes, 0)
        self.assertLess(result.peak_bytes, parse_budget("512MB"))

    def test_over_budget_is_killed(self):
        result = run_check(
            [PY, os.path.join(EXAMPLES, "heavy_demo.py"), "600"],
            parse_budget("256MB"), timeout=60)
        self.assertEqual(result.status, "over_budget", result.to_dict())
        self.assertEqual(result.cli_exit_code, 1)
        self.assertTrue(result.killed_for_budget)
        self.assertGreater(result.peak_bytes, parse_budget("256MB"))

    def test_failed_command_exit_2(self):
        result = run_check(
            [PY, "-c", "import sys; sys.exit(3)"],
            parse_budget("512MB"), timeout=30)
        self.assertEqual(result.status, "command_failed")
        self.assertEqual(result.cli_exit_code, 2)

    def test_json_report_shape(self):
        result = run_check(
            [PY, "-c", "import time; time.sleep(0.3)"],
            parse_budget("512MB"), timeout=30)
        data = json.loads(json.dumps(result.to_dict()))
        for key in ("command", "budget_bytes", "peak_bytes",
                    "wall_seconds", "exit_code", "status",
                    "killed_for_budget", "headroom_percent",
                    "budget_human", "peak_human", "platform"):
            self.assertIn(key, data)
        self.assertEqual(data["budget_bytes"], 512 * 1024 ** 2)


if __name__ == "__main__":
    unittest.main()
