from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix", "POSIX backup helper required")
class BackupRetentionTests(unittest.TestCase):
    def setUp(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("run backup tests as an unprivileged user")

    def run_backup(
        self, count: str, *, link: bool = False, future: bool = False
    ) -> tuple[subprocess.CompletedProcess[str], int]:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            saved = data / "saved"
            saved.mkdir()
            (saved / "world.sav").write_bytes(b"save data")
            backups = data / "backups"
            backups.mkdir()
            for number in range(12):
                archive = backups / f"saved-{number:02d}.tar.gz"
                archive.touch()
                timestamp = (4102444800 if future else 0) + number + 1
                os.utime(archive, (timestamp, timestamp))
            destination = backups
            if link:
                destination = data / "archive destination"
                destination.symlink_to(backups, target_is_directory=True)
            env = {
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "DATA_DIR": str(data),
                "BACKUP_DIR": str(destination),
                "KEEP_BACKUPS": count,
            }
            result = subprocess.run(
                ["bash", str(ROOT / "scripts/backup.sh")],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                published = Path(result.stdout.strip().removeprefix("Created "))
                self.assertTrue(published.is_file(), result.stdout)
            return result, len(list(backups.glob("saved-*.tar.gz")))

    def test_zero_prefixed_limits_are_decimal(self) -> None:
        for value, expected in (("08", 8), ("010", 10), ("000", 13)):
            with self.subTest(value=value):
                result, remaining = self.run_backup(value)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                self.assertEqual(remaining, expected)

    def test_overflow_is_rejected_before_writing(self) -> None:
        for value in ("9223372036854775807", "18446744073709551617"):
            with self.subTest(value=value):
                result, remaining = self.run_backup(value)
                self.assertEqual(result.returncode, 2)
                self.assertIn("KEEP_BACKUPS is too large", result.stderr)
                self.assertEqual(remaining, 12)

    def test_retains_current_archive_if_old_archive_has_future_mtime(self) -> None:
        result, remaining = self.run_backup("1", future=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(remaining, 1)

    def test_prunes_archives_in_symlinked_destination(self) -> None:
        result, remaining = self.run_backup("2", link=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(remaining, 2)

    def test_unreadable_directory_preserves_archives_and_reports_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "saved").mkdir()
            backups = data / "backups"
            backups.mkdir()
            (backups / "saved-old.tar.gz").write_bytes(b"old")
            backups.chmod(0o300)
            try:
                result = subprocess.run(
                    ["bash", str(ROOT / "scripts/backup.sh")],
                    env={
                        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                        "DATA_DIR": directory,
                        "BACKUP_DIR": str(backups),
                        "KEEP_BACKUPS": "1",
                    },
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            finally:
                backups.chmod(0o700)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("retention failed", result.stderr)
            self.assertEqual((backups / "saved-old.tar.gz").read_bytes(), b"old")
            self.assertEqual(len(list(backups.glob("saved-*.tar.gz"))), 2)


if __name__ == "__main__":
    unittest.main()
