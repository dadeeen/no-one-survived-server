import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix" and shutil.which("jq"), "POSIX and jq required")
class ReleaseTagTests(unittest.TestCase):
    def run_check(self, tag: str, **registry: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as directory:
            docker = Path(directory) / "docker"
            docker.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "assert sys.argv[1:4] == ['buildx', 'imagetools', 'inspect']\n"
                "ref = sys.argv[4]\n"
                "version = json.loads(os.environ['MOCK_REGISTRY']).get(ref.split(':')[-1])\n"
                "if version is None or version == 'unauthorized':\n"
                "    print(f'ERROR: {ref}: {version or \"not found\"}', file=sys.stderr)\n"
                "    sys.exit(1)\n"
                "print(json.dumps({'config': {'Labels': {'org.opencontainers.image.version': version}}}))\n"
            )
            docker.chmod(0o755)
            return subprocess.run(
                [
                    "bash",
                    str(ROOT / "scripts/check-release-tags.sh"),
                    "registry/game",
                    tag,
                ],
                env=os.environ
                | {
                    "PATH": directory + os.pathsep + os.environ["PATH"],
                    "MOCK_REGISTRY": json.dumps(registry),
                },
                text=True,
                capture_output=True,
                timeout=10,
            )

    def test_only_advance_each_stable_alias(self) -> None:
        for tag, published, latest, minor in (
            ("v0.1.0", {}, True, True),
            ("v1.10.1", {"latest": "1.9.9"}, True, True),
            ("v1.2.11", {"latest": "2.0.0", "1.2": "1.2.9"}, False, True),
            ("v1.2.9", {"latest": "2.0.0", "1.2": "1.2.11"}, False, False),
            ("v3.0.0-rc.2", {}, False, False),
        ):
            with self.subTest(tag=tag):
                result = self.run_check(tag, **published)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    result.stdout.splitlines(),
                    [
                        f"publish_latest={str(latest).lower()}",
                        f"publish_minor={str(minor).lower()}",
                    ],
                )

    def test_invalid_or_unverifiable_tags_fail(self) -> None:
        for tag, published in (
            ("v1.2.3", {"1.2.3": "1.2.3"}),
            ("v1.2.3", {"1.2.3": "unauthorized"}),
            ("v1.2.3", {"latest": "unauthorized"}),
            ("v1.2.3", {"1.2": "dev"}),
            ("v1.02.3", {}),
            ("v1.2.3-rc.01", {}),
        ):
            with self.subTest(tag=tag, published=published):
                self.assertNotEqual(self.run_check(tag, **published).returncode, 0)
