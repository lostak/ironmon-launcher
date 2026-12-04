"""A function that imports a module inside one branch and uses it outside that branch raises UnboundLocalError
whenever the branch didn't run. host.poll_keys did exactly that (2026-12-04): the launcher's F11 / Rules / Esc keys
stopped working until the Rules panel had been opened. This walks the launcher's code and flags every such use."""
import ast
import os
import unittest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Launcher", "app")


def _blocks(func):
    """(import node, the statement list it sits in) for imports nested in a block of func, not at its top level."""
    out = []

    def walk(stmts, top):
        for st in stmts:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            if isinstance(st, (ast.Import, ast.ImportFrom)) and not top:
                out.append((st, stmts))
            for field in ("body", "orelse", "finalbody", "handlers"):
                sub = getattr(st, field, None)
                if isinstance(sub, list) and sub:
                    if field == "body" and isinstance(st, ast.Try) and top and st.handlers and all(
                            h.body and isinstance(h.body[-1], (ast.Return, ast.Raise)) for h in st.handlers):
                        walk(sub, True)   # try: import x / except: return  -> x is bound wherever it's used after
                    elif field == "handlers":
                        for h in sub:
                            walk(h.body, False)
                    else:
                        walk(sub, False)
            if isinstance(st, ast.Match):
                for c in st.cases:
                    walk(c.body, False)
    walk(func.body, True)
    return out


def _span(stmts):
    return stmts[0].lineno, max(getattr(s, "end_lineno", s.lineno) for s in stmts)


def problems(path):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    found = []
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        nested = _blocks(func)
        if not nested:
            continue
        # names bound by a top-level import or assignment of the function are always bound: skip those
        top_bound = set()
        for st in func.body:
            if isinstance(st, (ast.Import, ast.ImportFrom)):
                top_bound |= {(a.asname or a.name).split(".")[0] for a in st.names}
        for imp, stmts in nested:
            lo, hi = _span(stmts)
            for a in imp.names:
                name = (a.asname or a.name).split(".")[0]
                if name in top_bound:
                    continue
                # every block that imports this name counts as covering its own lines
                covered = [_span(s) for i, s in nested if any((x.asname or x.name).split(".")[0] == name
                                                                 for x in i.names)]
                for node in ast.walk(func):
                    if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load):
                        if not any(a_ <= node.lineno <= b_ for a_, b_ in covered):
                            found.append(f"{os.path.basename(path)}:{node.lineno} {func.name}() uses {name}, "
                                         f"imported only inside lines {lo}-{hi}")
    return sorted(set(found))


class LocalImports(unittest.TestCase):
    def test_no_branch_only_imports_used_outside(self):
        bad = []
        for fn in sorted(os.listdir(APP)):
            if fn.endswith(".py"):
                bad += problems(os.path.join(APP, fn))
        self.assertEqual(bad, [], "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
