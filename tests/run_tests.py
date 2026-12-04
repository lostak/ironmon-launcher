"""Runs the whole launcher test suite:   python tests\\run_tests.py   (from C:\\Users\\<you>\\Ironmon)

Options:
  --fast       skip the randomizer runs (the seed pipeline); about 2 s instead of ~15 s
  --warnings   show ResourceWarnings and the like (hidden by default; the launcher has many)
  -v           list every test
  <pattern>    only test files matching it, e.g.  run_tests.py server

Exit code 0 means everything passed or failed as expected. A known issue (REVIEW.md item) that now
passes counts as a failure: the fix landed, so delete its @known_issue marker.
"""
import os
import sys
import time
import unittest
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv):
    fast = "--fast" in argv
    verbose = "-v" in argv
    show_warnings = "--warnings" in argv
    pattern = next((a for a in argv if not a.startswith("-")), None)
    if fast:
        os.environ["IRONMON_FAST"] = "1"
    if not show_warnings:
        warnings.simplefilter("ignore")
    sys.path.insert(0, HERE)
    import sandbox

    suite = unittest.defaultTestLoader.discover(HERE, pattern=f"test_*{pattern}*.py" if pattern else "test_*.py", top_level_dir=HERE)
    start = time.time()
    result = unittest.TextTestRunner(verbosity=2 if verbose else 1, warnings="ignore" if not show_warnings else None).run(suite)

    def name(test):
        return f"{type(test).__module__}.{type(test).__qualname__}.{test._testMethodName}"

    print()
    print(f"Sandbox: {sandbox.get().root}  ({time.time() - start:.1f} s)")
    if result.expectedFailures:
        print(f"\nKnown issues still open ({len(result.expectedFailures)}), see REVIEW.md:")
        for test, _ in result.expectedFailures:
            print(f"  - {sandbox.KNOWN_ISSUES.get(name(test), '?')}   [{test._testMethodName}]")
    if result.unexpectedSuccesses:
        print(f"\nFIXED, remove the @known_issue marker ({len(result.unexpectedSuccesses)}):")
        for test in result.unexpectedSuccesses:
            print(f"  - {sandbox.KNOWN_ISSUES.get(name(test), '?')}   [{name(test)}]")
    if result.skipped:
        print(f"\nSkipped ({len(result.skipped)}): " + "; ".join(sorted({why for _, why in result.skipped})))
    bad = len(result.failures) + len(result.errors)
    print(f"\n{'FAILED' if bad or result.unexpectedSuccesses else 'OK'}: {result.testsRun} tests, {bad} failing, "
          f"{len(result.expectedFailures)} known issues, {len(result.unexpectedSuccesses)} newly fixed")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
