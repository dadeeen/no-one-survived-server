"""Run the complete Linux CI suite and report missing test coverage as a failure."""

import sys
import unittest


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.skipped:
        print(
            f"CI requires all tests to run ({len(result.skipped)} skipped).",
            file=sys.stderr,
        )
    sys.exit(
        0 if result.testsRun and result.wasSuccessful() and not result.skipped else 1
    )
