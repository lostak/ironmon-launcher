"""Runs the whole launcher test suite:   python tests\\run_tests.py   (from C:\\Users\\<you>\\Ironmon)

Options:
  --fast       skip the randomizer runs (the seed pipeline); about 2 s instead of ~15 s
  --warnings   show ResourceWarnings and the like (hidden by default; the launcher has many)
  -v           list every test
  <pattern>    only test files matching it, e.g.  run_tests.py server

The run is hermetic (tests/hermetic.py): nothing may reach the internet, and the output survives a cp1252 console.

Exit code 0 means everything passed or failed as expected. A known issue (REVIEW.md item) that now
passes counts as a failure: the fix landed, so delete its @known_issue marker.
"""
import os
import re
import subprocess
import sys
import time
import unittest
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv):
    fast = "--fast" in argv
    verbose = "-v" in argv
    show_warnings = "--warnings" in argv
    pattern = next((re.sub(r"^test_|\.py$", "", os.path.basename(a)) for a in argv if not a.startswith("-")), None)   # a file's whole name does too
    if fast:
        os.environ["IRONMON_FAST"] = "1"
    if not show_warnings:
        warnings.simplefilter("ignore")
    sys.path.insert(0, HERE)
    import hermetic
    hermetic.safe_console()
    hermetic.offline()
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
    stats_ok = run_stats_module(pattern, verbose)
    if pattern and not result.testsRun and stats_ok is None:   # a slip in the name must not read as "OK: 0 tests"
        print(f"\nNo test file has {pattern!r} in its name.")
        return 1
    return 0 if result.wasSuccessful() and stats_ok is not False else 1


def run_stats_module(pattern, verbose):
    """modules/stats has its own tests (the stats math behind the Log tab, Stats tab and overlay). They run in a
    separate Python so the launcher's sandbox and the real modules/stats folder never share an imported ironstats."""
    folder = os.path.join(os.path.dirname(HERE), "modules", "stats")
    if not os.path.isdir(os.path.join(folder, "tests")):
        return True
    # through hermetic.py: offline and with a safe console, like the launcher's tests
    cmd = [sys.executable, os.path.join(HERE, "hermetic.py"), "-m", "unittest", "discover", "-s", "tests", "-p", f"test_*{pattern}*.py" if pattern else "test_*.py"]
    if verbose:
        cmd.append("-v")
    print("\nStats module (modules/stats/tests):")
    done = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (done.stdout + done.stderr).strip()
    if done.returncode == 5:  # "no tests ran": the pattern picked only launcher test files
        print("  none match")
        return None
    lines = out.splitlines()
    print(out if verbose or done.returncode else "  " + "  ".join(l for l in lines if l.startswith(("Ran ", "OK"))))
    return done.returncode == 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
