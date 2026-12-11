"""A backslash in a normal Python string that isn't a real escape ("ROM\\Hacks", "tools\\make_port") is a
SyntaxWarning since Python 3.12 and will become a SyntaxError in a later Python, which would stop the launcher from
starting at all. Windows paths in UI text and docstrings are the usual cause. This compiles every .py in the repo
with that warning turned into an error."""
import os
import unittest
import warnings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {".git", "__pycache__", "node_modules", "ROM", "SAVES"}


def _py_files():
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP and not x.startswith(".")]
        for f in files:
            if f.endswith(".py"):
                yield os.path.join(d, f)


class EscapeSequences(unittest.TestCase):
    def test_no_invalid_escapes(self):
        bad = []
        for path in _py_files():
            with open(path, encoding="utf-8", errors="replace") as fh:
                src = fh.read()
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                try:
                    compile(src, path, "exec")
                except SyntaxError:
                    continue   # a real syntax error is some other test's business
            for w in caught:
                if issubclass(w.category, (SyntaxWarning, DeprecationWarning)) and "escape" in str(w.message):
                    bad.append(f"{os.path.relpath(path, ROOT)}:{w.lineno}: {w.message}")
        self.assertEqual(bad, [], "double the backslash (or use a raw string):\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
