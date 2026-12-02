"""End-to-end launcher checks using the actual prebuilt PObserve JAR."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[1]
JAVA_READY = shutil.which("java") and (ROOT / "dist/warehouse-observer-0.1.0.jar").is_file()
POWERSHELL = shutil.which("powershell.exe")


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.targets.extend(value for name, value in attrs if name == "href")


class LauncherTests(unittest.TestCase):
    def run_launcher(self, arguments=(), powershell=False):
        # A different working directory and paths with spaces exercise ZIP usage.
        with tempfile.TemporaryDirectory(prefix="warehouse launcher ") as tmp:
            output = Path(tmp) / "run results"
            command = ([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(ROOT / "run.ps1"), "-PythonPath", sys.executable, "-OutputRoot", str(output)]
                       if powershell else [sys.executable, str(ROOT / "run_all.py"),
                                           "--output-root", str(output)])
            result = subprocess.run([*command, *arguments], cwd=tmp, capture_output=True,
                                    text=True, timeout=90)
            summaries = list(output.glob("*/summary.json"))
            self.assertEqual(1, len(summaries), result.stdout + result.stderr)
            path = summaries[0]
            summary = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(result.returncode, summary["exit_code"])
            links = Links()
            links.feed((path.parent / "report.html").read_text(encoding="utf-8"))
            for link in links.targets:
                self.assertTrue((path.parent / link).is_file(), link)
            if "reference" in summary:
                self.assertTrue((path.parent / "events.jsonl").stat().st_size > 0)
                self.assertEqual({"safety", "regulation", "traffic"}, set(summary["pobserve"]))
            return result, summary

    @unittest.skipUnless(JAVA_READY, "Requires Java 17+ and the prebuilt JAR")
    def test_baseline_runs_actual_monitors_and_reports_overlapping_candidates(self):
        result, summary = self.run_launcher()
        self.assertEqual(0, result.returncode)
        self.assertEqual("complete", summary["status"])
        self.assertEqual(1, summary["reference"]["counts"]["bothCandidates"])
        self.assertEqual("pass", summary["pobserve"]["safety"]["status"])
        for spec in ("regulation", "traffic"):
            self.assertEqual("candidate found", summary["pobserve"][spec]["status"])

    @unittest.skipUnless(JAVA_READY, "Requires Java 17+ and the prebuilt JAR")
    def test_suspension_delivers_both_tasks_without_candidates(self):
        result, summary = self.run_launcher(["--policy", "suspend"])
        self.assertEqual(0, result.returncode)
        self.assertEqual(2, summary["reference"]["counts"]["delivered"])
        self.assertEqual(0, summary["reference"]["counts"]["sanctioned"])
        self.assertTrue(all(item["status"] == "pass" for item in summary["pobserve"].values()))

    @unittest.skipUnless(JAVA_READY, "Requires Java 17+ and the prebuilt JAR")
    def test_unsafe_authorization_is_a_failure_but_still_produces_all_reports(self):
        result, summary = self.run_launcher(["--unsafe-human", "--human-at", "4"])
        self.assertEqual(1, result.returncode)
        self.assertEqual("violations", summary["status"])
        self.assertEqual("violation", summary["pobserve"]["safety"]["status"])
        self.assertTrue(summary["reference"]["violations"])

    @unittest.skipUnless(JAVA_READY, "Requires Java 17+ and the prebuilt JAR")
    def test_early_stop_is_inconclusive(self):
        result, summary = self.run_launcher(["--seconds", "2"])
        self.assertEqual(3, result.returncode)
        self.assertEqual("inconclusive", summary["status"])

    def test_missing_java_has_an_actionable_error_report(self):
        result, summary = self.run_launcher(["--java", "warehouse-missing-java-executable"])
        self.assertEqual(2, result.returncode)
        self.assertEqual("error", summary["status"])
        self.assertIn("warehouse-missing-java-executable", summary["error"])
        self.assertNotIn("simulation", summary)

    @unittest.skipUnless(JAVA_READY and os.name == "nt" and POWERSHELL, "Requires Windows PowerShell and Java")
    def test_windows_powershell_wrapper_from_another_directory(self):
        result, summary = self.run_launcher(["-Policy", "suspend"], powershell=True)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("suspend", summary["policy"])
        self.assertEqual("complete", summary["status"])

    @unittest.skipUnless(os.name == "nt" and POWERSHELL, "Requires Windows PowerShell")
    def test_windows_wrapper_missing_python_returns_actionable_error(self):
        result = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                 str(ROOT / "run.ps1"), "-PythonPath", "warehouse-missing-python-executable"],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(2, result.returncode)
        self.assertIn("Python 3.10+", result.stderr)


if __name__ == "__main__":
    unittest.main()
