"""Standard keys and the right-click menu on the launcher page (pc-setup#44, 2026-12-18).

  Ctrl+R / F5      refresh the open tab's data where it is (tab, filters, search, scroll and focus stay); never the
                   page reload that loses your place (Ctrl+Shift+R and Ctrl+F5 still reload)
  Ctrl+F           the open tab's search box (Attempt log, Pokédex, Help); elsewhere the browser's Find
  Esc              closes the open dialog, or the message bar
  Enter            submits a one-line form (the edit dialog; data-enter boxes press their button)
  Ctrl+C/X/V/A/Z/Y and the right-click menu: the browser's own, and nothing on the page blocks them
None of these fire while typing in a box, and the Ironmon window's own single keys (the Rules key `, a letter you bound)
stand down while a box on the page has the keyboard (/api/typing, host.poll_keys, bindings.types_text).

The browser half (tests/keys_sweep.js: real key presses in headless Chromium, checking what each one did) runs with
IRONMON_BROWSER=1 or IRONMON_AXE=1 (needs node and playwright). app/textmenu.py's Tk boxes: test_text_menu.py.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request

import sandbox

box = sandbox.get()
A, core, server = box.attempts, box.core, box.server
from app import bindings  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def read(*parts):
    with open(os.path.join(box.root, *parts), encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n")


def page():
    return read("Launcher", "ui", "index.html")


def keys_block():
    h = page()
    i = h.index("// ---------------------------------------------------------------- standard keys (pc-setup#44")
    return h[i:h.index("</script>", i)]


def node(js):
    if not shutil.which("node"):
        raise unittest.SkipTest("needs node")
    out = subprocess.run(["node", "-"], input=js, capture_output=True, encoding="utf-8", errors="replace", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class WhileTyping(unittest.TestCase):
    """What counts as typing in a box, run in node on the page's own isTyping()."""

    def test_is_typing(self):
        fn = re.search(r"function isTyping\(el=document\.activeElement\)\{.*?\n\}", keys_block(), re.S).group(0)
        js = ("const document={activeElement:null,body:{}};" + fn + """
const el=(tagName,type,extra)=>Object.assign({tagName,type:type||"",disabled:false,isContentEditable:false},extra||{});
const cases=[["INPUT","text"],["INPUT","search"],["INPUT","number"],["INPUT","time"],["INPUT",""],["TEXTAREA"],["SELECT"],
  ["INPUT","checkbox"],["INPUT","radio"],["INPUT","button"],["INPUT","file"],["INPUT","range"],["BUTTON"],["DIV"],["A"]];
const out=cases.map(([t,ty])=>isTyping(el(t,ty)));
out.push(isTyping(el("DIV","",{isContentEditable:true})),isTyping(el("INPUT","text",{disabled:true})),isTyping(null),isTyping(document.body));
console.log(JSON.stringify(out))""")
        self.assertEqual(node(js), [True, True, True, True, True, True, True,
                                    False, False, False, False, False, False, False, False,
                                    True, False, False, False])

    def test_shortcuts_check_it(self):
        k = keys_block()
        self.assertIn("if(!typing)refreshData();", k)                       # F5 / Ctrl+R: no refresh while typing
        self.assertIn("e.preventDefault();   // never the page reload", k)   # ...and never the reload either
        self.assertIn('if(typing||document.querySelector("dialog[open]")||!box||!box.getClientRects().length)return;', k)
        self.assertIn('if(k==="Escape"&&!typing&&', k)
        # the "/" key of the Log tab already stands down in boxes
        self.assertIn("if(a&&(/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)||a.isContentEditable))return;", page())


class Page(unittest.TestCase):
    def test_nothing_blocks_the_right_click_menu(self):
        h = page()
        self.assertNotRegex(h, r"contextmenu", "the browser's own Cut/Copy/Paste/Select all menu must stay")
        css = h[h.index("<style>"):h.index("</style>")]
        for rule in re.findall(r"([^{}]+)\{[^}]*user-select:\s*none", css):
            self.assertNotRegex(rule, r"\b(input|textarea|td|p|body|main)\b", f"text can't be selected in {rule}")

    def test_enter_targets_are_buttons(self):
        h = page()
        targets = re.findall(r'data-enter="([A-Za-z0-9]+)"', h)
        self.assertEqual(sorted(targets), ["bAdd", "bMake", "lvStart", "shareImport"])
        for t in targets:
            self.assertRegex(h, r'<button[^>]*id="%s"' % t)

    def test_every_tab_has_a_refresh_and_searches_exist(self):
        k = keys_block()
        for call in ("loadLog()", "loadStats()", "loadMods()", "loadGames()", "showHelp(helpPage)", "renderDex()"):
            self.assertIn(call, k)
        for tab, sid in (("log", "logSearch"), ("dex", "dexSearch"), ("help", "helpSearch")):
            self.assertIn(f'{tab}:"{sid}"', k)
            self.assertIn(f'id="{sid}"', page())
        self.assertIn("keepFocus(refreshTab)", k)   # the focus and half-typed text come back after a refresh

    def test_scripts_parse(self):
        if not shutil.which("node"):
            self.skipTest("needs node")
        h = page()
        for i, js in enumerate(re.findall(r"<script>(.*?)</script>", h, re.S)):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as t:
                t.write(js)
            self.addCleanup(os.remove, t.name)
            r = subprocess.run(["node", "--check", t.name], capture_output=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)


class TypingStandsDownTheWindowKeys(unittest.TestCase):
    def test_keys_that_type(self):
        vk = bindings.VK
        for name in ("Backtick", "A", "Z", "Number0", "Keypad5", "Space", "Enter", "Backspace", "Delete", "Left",
                     "Home", "Minus", "Slash", "Semicolon", "Tab"):
            with self.subTest(name):
                self.assertTrue(bindings.types_text(vk[name]))
        for name in ("F1", "F11", "F24", "Pause", "ScrollLock", "CapsLock"):
            with self.subTest(name):
                self.assertFalse(bindings.types_text(vk[name]))
        self.assertFalse(bindings.types_text(None))
        self.assertFalse(bindings.types_text(0x1B))   # Esc

    def test_the_default_keys(self):
        keys = bindings.launcher_keys(bindings.defaults())
        self.assertTrue(bindings.types_text(keys["rules"][0]))         # ` stands down while typing
        self.assertFalse(bindings.types_text(keys["fullscreen"][0]))   # F11 still works

    def test_the_window_asks(self):
        src = read("Launcher", "app", "host.py")
        poll = src[src.index("    def poll_keys(self):"):src.index("    # ------------------------------------------------------------ layout")]
        self.assertIn("if fg not in (self.game, self.top) and server.typing():", poll)   # the page has the keyboard
        self.assertIn("full_key = 0 if bindings.types_text(full_vk) else full_key", poll)
        self.assertIn("rules_key = 0 if bindings.types_text(rules_vk) else rules_key", poll)
        # the controller buttons for the same keys still work
        self.assertIn("f11 = full_key or self.pad_pressed(full_pad)", poll)
        self.assertIn("grave = rules_key or self.pad_pressed(rules_pad)", poll)

    def post(self, body, ctype="application/json"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/typing", data=json.dumps(body).encode(),
                                     headers={"Content-Type": ctype, "Origin": f"http://127.0.0.1:{self.port}"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)

    def test_the_page_says_so(self):
        self.port = box.start_server()
        self.addCleanup(server.TYPING.update, on=False, t=0.0)
        self.assertEqual(self.post({"on": True}), {"ok": True, "typing": True})
        self.assertTrue(server.typing())
        self.assertEqual(self.post({"on": False}), {"ok": True, "typing": False})
        self.assertFalse(server.typing())
        self.assertEqual(self.post({"on": "yes"})["typing"], False)   # only a real true counts
        self.post({"on": True})
        # a page that went away mid-word doesn't silence the window's keys for long
        self.assertTrue(server.typing(time.time() + server.TYPING_FOR - 1))
        self.assertFalse(server.typing(time.time() + server.TYPING_FOR + 1))
        with self.assertRaises(urllib.error.HTTPError) as e:   # like every POST: JSON from the page only
            self.post({"on": True}, ctype="text/plain")
        self.assertEqual(e.exception.code, 415)
        e.exception.close()


@unittest.skipUnless(os.environ.get("IRONMON_AXE") or os.environ.get("IRONMON_BROWSER"),
                     "browser sweep: set IRONMON_BROWSER=1 (needs node and playwright)")
class KeysSweep(unittest.TestCase):
    """tests/keys_sweep.js on the real server with a made-up log: every key and menu item checked by its result."""

    def test_keys(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("needs node")
        saved = open(A.LOG_FILE, encoding="utf-8").read() if os.path.exists(A.LOG_FILE) else None
        self.addCleanup(self.put_back, A.LOG_FILE, saved)
        db, now = A.load(), time.time()
        for i in range(1, 9):
            r = A._new("emerald-kaizo", i, now - (9 - i) * 3600)
            r.update(status="Died", starter=["Mudkip", "Treecko", "Torchic"][i % 3], badges=i % 4, level=10 + i,
                     ended=now - (9 - i) * 3600 + 900, playtime=900, furthest="Leader Roxanne" if i % 2 else None,
                     killerTrainer="Leader Norman", cause="Crit", notes="boss fight" if i % 2 else "")
            db["attempts"][r["id"]] = r
        A.save(db)
        port = box.start_server()
        script = os.path.join(HERE, "keys_sweep.js")
        out = subprocess.run([node_bin, script, f"http://127.0.0.1:{port}/"], capture_output=True, encoding="utf-8",
                             errors="replace", timeout=600)
        if out.returncode == 2 and "Cannot find module 'playwright'" in out.stderr:
            self.skipTest("needs playwright for node")
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])
        found = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(found, [], json.dumps(found, indent=1)[:4000])

    @staticmethod
    def put_back(path, text):
        if text is None:
            if os.path.exists(path):
                os.remove(path)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)


if __name__ == "__main__":
    unittest.main()
