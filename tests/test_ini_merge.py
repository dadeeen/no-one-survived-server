from __future__ import annotations

import codecs
import tempfile
import unittest
from pathlib import Path

from nos_server.ini_merge import merge_ini


class IniMergeTests(unittest.TestCase):
    def test_preserves_bom_byte_order_and_windows_line_endings(self) -> None:
        for bom, encoding in (
            (b"", "utf-8"),
            (codecs.BOM_UTF8, "utf-8"),
            (codecs.BOM_UTF16_LE, "utf-16-le"),
            (codecs.BOM_UTF16_BE, "utf-16-be"),
        ):
            with (
                self.subTest(encoding=encoding, bom=bom),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = Path(directory)
                template = root / "template.ini"
                path = root / "Game.ini"
                before = "; Grüße\r\n[ServerSetting]\r\nServerName=Old\r\n"
                template.write_bytes(bom + before.encode(encoding))
                updates = {"ServerSetting": {"ServerName": "世界", "Region": "EU"}}
                expected = before.replace("Old", "世界") + "Region=EU\r\n"
                for _ in range(2):
                    merge_ini(path, updates, template)
                    self.assertEqual(path.read_bytes(), bom + expected.encode(encoding))

    def test_array_overrides_preserve_manual_entries_and_repeat_idempotently(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Game.ini"
            original = "[Maps]\n+Map=One\n+Map=Two\n[Other]\nKey=1\n[maps]\n.Map=Two\n"
            path.write_text(original, encoding="utf-8")
            updates = {
                "Maps": {
                    "!Map": "ClearArray",
                    "+Map": "Three",
                    ".Map": "Two",
                    "-Map": "Four",
                }
            }
            merge_ini(path, updates)
            once = path.read_text(encoding="utf-8")
            self.assertTrue(once.startswith(original))
            self.assertEqual(
                [
                    line
                    for line in once[len(original) :].splitlines()
                    if not line.startswith(";")
                ],
                ["!Map=ClearArray", "+Map=Three", ".Map=Two", "-Map=Four"],
            )
            merge_ini(path, updates)
            self.assertEqual(path.read_text(encoding="utf-8"), once)
            merge_ini(path, {"Maps": {"+Map": "Four"}})
            changed = path.read_text(encoding="utf-8")
            self.assertTrue(changed.startswith(original))
            self.assertEqual(
                [
                    line
                    for line in changed[len(original) :].splitlines()
                    if not line.startswith(";")
                ],
                ["+Map=Four"],
            )

    def test_applying_mixed_overrides_twice_is_byte_stable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Game.ini"
            path.write_text("[Maps]\n+Enabled=One\n\n", encoding="utf-8")
            updates = {
                "Maps": {"+Enabled": "Two", "Description": "Maps", ".Enabled": "One"},
                "Other": {"Display": "yes"},
            }
            merge_ini(path, updates)
            once = path.read_bytes()
            merge_ini(path, updates)
            self.assertEqual(path.read_bytes(), once)
            self.assertEqual(once.count(b"+Enabled=One"), 1)
            self.assertEqual(once.count(b"+Enabled=Two"), 1)
            self.assertEqual(once.count(b".Enabled=One"), 1)

    def test_preserves_comments_unknown_keys_and_updates_selected_values(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Game.ini"
            path.write_text(
                "; top comment\n[ServerSetting]\nServerName=Old\nUnknown=Keep\n\n[GameSettings]\nPVP=False\n",
                encoding="utf-8",
            )
            merge_ini(
                path,
                {
                    "ServerSetting": {"ServerName": "New", "MaxPlayers": "8"},
                    "GameSettings": {"PVP": "True"},
                    "FutureSection": {"FutureKey": "FutureValue"},
                },
            )
            result = path.read_text(encoding="utf-8")
            self.assertIn("; top comment", result)
            self.assertIn("ServerName=New", result)
            self.assertIn("Unknown=Keep", result)
            self.assertIn("MaxPlayers=8", result)
            self.assertIn("PVP=True", result)
            self.assertIn("[FutureSection]", result)
            self.assertIn("FutureKey=FutureValue", result)

    def test_uses_template_for_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / "template.ini"
            target = root / "nested" / "Game.ini"
            template.write_text(
                "[ServerSetting]\nServerName=Template\n", encoding="utf-8"
            )
            merge_ini(target, {"ServerSetting": {"ServerName": "Configured"}}, template)
            self.assertEqual(
                target.read_text(encoding="utf-8"),
                "[ServerSetting]\nServerName=Configured\n",
            )

    def test_case_variant_sections_are_merged_instead_of_replaced(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Game.ini"
            merge_ini(
                path,
                {
                    "ServerSetting": {"Password": "secret", "AdminPassword": "admin"},
                    "serversetting": {"FutureSetting": "enabled"},
                },
            )
            result = path.read_text(encoding="utf-8")
        self.assertIn("[ServerSetting]", result)
        self.assertIn("Password=secret", result)
        self.assertIn("AdminPassword=admin", result)
        self.assertIn("FutureSetting=enabled", result)
        self.assertNotIn("[serversetting]", result)


if __name__ == "__main__":
    unittest.main()
