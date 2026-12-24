from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class SecurityWorkflowTests(unittest.TestCase):
    def test_release_checks_candidate_before_push(self) -> None:
        workflow = (ROOT / ".github/workflows/publish.yml").read_text(encoding="utf-8")
        scan = workflow.index("image-ref: nos-release-candidate:")
        gate = workflow.index("run: bash scripts/check-image-vulnerabilities.sh")
        self.assertLess(scan, gate)
        self.assertLess(gate, workflow.index("uses: docker/build-push-action@"))

    def test_scheduled_scan_checks_out_its_policy_script(self) -> None:
        workflow = (ROOT / ".github/workflows/security-scan.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("uses: actions/checkout@", workflow)
        self.assertLess(
            workflow.index("uses: actions/checkout@"),
            workflow.index("run: bash scripts/check-image-vulnerabilities.sh"),
        )


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "bash/jq required")
class ImageSecurityTests(unittest.TestCase):
    def run_report(self, report: object) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scan.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            return subprocess.run(
                [
                    "bash",
                    str(ROOT / "scripts/check-image-vulnerabilities.sh"),
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )

    @staticmethod
    def report(findings: object) -> dict[str, object]:
        return {
            "SchemaVersion": 2,
            "Results": [
                {
                    "Target": "image (debian 13)",
                    "Class": "os-pkgs",
                    "Type": "debian",
                    "Vulnerabilities": findings,
                }
            ],
        }

    def test_accepts_clean_reports(self) -> None:
        for findings in (None, []):
            with self.subTest(findings=findings):
                self.assertEqual(self.run_report(self.report(findings)).returncode, 0)

    def test_blocks_fixable_high_and_critical_findings(self) -> None:
        for severity in ("HIGH", "CRITICAL"):
            with self.subTest(severity=severity):
                result = self.run_report(
                    self.report([{"Severity": severity, "FixedVersion": "1.2.3"}])
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("gate passed", result.stdout)

    def test_keeps_unfixed_critical_findings_visible(self) -> None:
        result = self.run_report(self.report([{"Severity": "CRITICAL"}]))
        self.assertEqual(result.returncode, 0)
        self.assertIn("::warning::", result.stdout)
        self.assertIn("1 CRITICAL", result.stdout)

    def test_lists_unique_ids_but_counts_every_affected_package(self) -> None:
        critical = {"Severity": "CRITICAL", "VulnerabilityID": "CVE-2026-1234"}
        high = {
            "Severity": "HIGH",
            "VulnerabilityID": "GHSA-abcd-2345-6789",
            "FixedVersion": "1.2.3",
        }
        result = self.run_report(self.report([critical, critical, high]))
        self.assertNotEqual(result.returncode, 0)
        warning, error = result.stdout.splitlines()
        self.assertIn("2 CRITICAL", warning)
        self.assertEqual(warning.count("CVE-2026-1234"), 1)
        self.assertIn("1 HIGH", error)
        self.assertIn("GHSA-abcd-2345-6789", error)
        self.assertNotIn("CVE-2026-1234", error)

    def test_does_not_log_untrusted_report_fields(self) -> None:
        result = self.run_report(
            self.report(
                [
                    {
                        "Severity": "CRITICAL",
                        "VulnerabilityID": "CVE-2026-1234\n::error::private",
                        "PkgName": "private",
                        "Description": "private",
                    },
                    {"Severity": "CRITICAL", "VulnerabilityID": 42},
                ]
            )
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("2 CRITICAL", result.stdout)
        self.assertIn("unknown", result.stdout)
        self.assertNotIn("private", result.stdout + result.stderr)
        self.assertNotIn("::error::", result.stdout)

    def test_rejects_reports_without_debian_package_scan(self) -> None:
        for kind, system in (("secret", "debian"), ("os-pkgs", "alpine")):
            with self.subTest(kind=kind, system=system):
                result = self.run_report(
                    {
                        "SchemaVersion": 2,
                        "Results": [{"Target": "image", "Class": kind, "Type": system}],
                    }
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("gate passed", result.stdout)

    def test_rejects_malformed_results(self) -> None:
        reports = (
            {},
            {"SchemaVersion": 2, "Results": []},
            {"SchemaVersion": 2, "Results": [None]},
            {"SchemaVersion": 2, "Results": [{}]},
            self.report("invalid"),
            self.report([None]),
            self.report([{}]),
            self.report([{"Severity": "critical", "FixedVersion": "1.2.3"}]),
            self.report([{"Severity": "HIGH", "FixedVersion": {}}]),
            self.report([{"Severity": "HIGH", "FixedVersion": 123}]),
        )
        for report in reports:
            with self.subTest(report=report):
                result = self.run_report(report)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("gate passed", result.stdout)

    def test_rejects_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [
                    "bash",
                    str(ROOT / "scripts/check-image-vulnerabilities.sh"),
                    str(Path(directory) / "missing.json"),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
