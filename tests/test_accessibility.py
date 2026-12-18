"""Accessibility of the launcher page (2026-12-15): keyboard, dialogs, labels and contrast in every palette.

An axe-core sweep (every tab and dialog, 1280 and 390 px, every palette) found white text on the red buttons (4.2:1),
red text on panels (3.9:1), unlabelled fields, ruleset cards whose spoken name didn't match their text, and a Pocket
grey page that was dark ink on a dark background. A keyboard pass found the 5 to 30 s background refreshes throwing
the focus back to the top of the page. All fixed; these checks keep them fixed and run offline (Python, plus node if
it's there). The browser sweep itself (tests/axe_sweep.js) runs with IRONMON_AXE=1 when playwright and axe-core are
installed:   set IRONMON_AXE=1 && python tests\\run_tests.py accessibility
"""
import html.parser
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
import unittest

import sandbox

box = sandbox.get()
from app import skins  # noqa: E402  (the sandbox copy)

UI = os.path.join(box.root, "Launcher", "ui", "index.html")
AA = 4.5


def page():
    with open(UI, encoding="utf-8") as f:
        return f.read()


def markup(html):
    """The page without its scripts and styles: the static markup."""
    return re.sub(r"<(script|style)\b.*?</\1>", "", html, flags=re.S)


class Fields(html.parser.HTMLParser):
    """Form fields and dialogs in the static markup, with what names them."""

    def __init__(self):
        super().__init__()
        self.fields, self.dialogs, self.ids, self.label_for = [], [], set(), set()
        self.open_labels = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "label":
            self.open_labels += 1
            if a.get("for"):
                self.label_for.add(a["for"])
        if tag in ("input", "select", "textarea") and a.get("type") != "hidden":
            self.fields.append((tag, a, self.open_labels > 0))
        if tag == "dialog":
            self.dialogs.append(a)

    def handle_endtag(self, tag):
        if tag == "label":
            self.open_labels -= 1


def parsed():
    p = Fields()
    p.feed(markup(page()))
    return p


def css_root(html):
    root = re.search(r":root\{(.*?)\}", html, re.S).group(1)
    return {k: v.strip() for k, v in re.findall(r"(--[\w-]+):([^;]+);", root)}


def full_hex(c):
    c = c.strip().lower()
    return "#" + "".join(ch * 2 for ch in c[1:]) if re.fullmatch(r"#[0-9a-f]{3}", c) else c


class Markup(unittest.TestCase):
    def test_every_field_has_a_name(self):
        p = parsed()
        self.assertGreater(len(p.fields), 20)
        for tag, a, wrapped in p.fields:
            named = wrapped or a.get("aria-label") or a.get("aria-labelledby") or a.get("id") in p.label_for
            self.assertTrue(named, f"<{tag} id={a.get('id')!r}> has no label")
            if a.get("aria-labelledby"):
                for ref in a["aria-labelledby"].split():
                    self.assertIn(ref, p.ids, f"<{tag} id={a.get('id')!r}> is labelled by a missing id {ref!r}")

    def test_every_dialog_is_named_by_its_heading(self):
        p, html = parsed(), page()
        self.assertGreaterEqual(len(p.dialogs), 10)
        for d in p.dialogs:
            ref = d.get("aria-labelledby")
            self.assertTrue(ref, f"dialog #{d.get('id')} has no aria-labelledby")
            body = re.search(rf'<dialog id="{d["id"]}"[^>]*>(.*?)</dialog>', html, re.S).group(1)
            self.assertRegex(body, rf'<h\d id="{ref}"', f"dialog #{d['id']}: #{ref} isn't a heading inside it")

    def test_dialogs_are_modal(self):
        """showModal() gives the focus trap, Esc to close and focus back where it was; show() would give none."""
        html = page()
        self.assertNotRegex(html, r'\$\("\w+Dlg"\)\.show\(\)|\$\("dlg"\)\.show\(\)')
        for d in parsed().dialogs:
            self.assertIn(f'$("{d["id"]}").showModal()', html, f"dialog #{d['id']} isn't opened with showModal()")

    def test_focus_is_never_hidden(self):
        html = page()
        self.assertNotRegex(html, r"outline:\s*(none|0)\b")
        self.assertIn(":focus-visible{outline:2px dashed var(--em2)", html)

    def test_empty_header_cells_are_named(self):
        self.assertNotIn("<th></th>", page())

    def test_ruleset_cards_are_named_by_their_text(self):
        """An aria-label that isn't the visible text breaks voice control ("click Kaizo"); the card's text names it."""
        html = page()
        line = next(l for l in html.splitlines() if '$("rules").innerHTML=' in l)
        self.assertNotIn("aria-label", line.split("<b>")[0])
        self.assertIn("</b> <small>", line)     # the spaces keep the words apart in the spoken name


class Keyboard(unittest.TestCase):
    def test_background_refreshes_keep_the_focus(self):
        """Every timer that redraws part of the page goes through keepFocus (it puts the focus back on the same
        control after a redraw, with any half-typed text). Only the gamepad poll, which draws nothing, doesn't."""
        html = page()
        self.assertIn("function keepFocus(fn)", html)
        self.assertIn("function focusKey(el)", html)
        calls = re.findall(r"setInterval\((.{0,40})", html)
        self.assertGreaterEqual(len(calls), 8)
        for c in calls:
            if c.startswith("()=>{for(const g of (navigator.getGamepa"):
                continue
            self.assertTrue(c.startswith("keepFocus("), f"setInterval({c}... redraws without keepFocus")

    def test_keep_focus_in_node(self):
        """keepFocus and focusKey with a tiny fake DOM: the focus goes back to the redrawn control with its text."""
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        html = page()
        start = html.index("function focusKey(el){")
        end = html.index("\n", html.index("{n.value=typed.v;", start))   # keepFocus's last line
        src = html[start:end]
        js = r"""
const CSS={escape:s=>String(s).replace(/["\\]/g,"\\$&")};
let active=null;const body={tagName:"BODY"};
function el(tag,attrs,host){const e={tagName:tag,id:attrs.id||"",attributes:Object.entries(attrs).filter(([k])=>k!=="id").map(([name,value])=>({name,value})),
  isConnected:true,value:attrs.value||"",selectionStart:0,selectionEnd:0,parentElement:host,
  getClientRects:()=>[1],focus(){active=e},setSelectionRange(s,t){e.selectionStart=s;e.selectionEnd=t}};return e}
let host={id:"tbl",closest(){return host},querySelectorAll:q=>kids.filter(k=>q===`#tbl ${k.tagName.toLowerCase()}${k.attributes.map(a=>`[${a.name}="${a.value}"]`).join("")}`)};
let kids=[el("BUTTON",{"data-e":"a#1"},host),el("BUTTON",{"data-e":"a#2"},host)];
const document={get activeElement(){return active},body,querySelectorAll:q=>q.startsWith("#tbl ")?host.querySelectorAll(q):q==="#note"?[note2]:[]};
""" + src + r"""
(async()=>{
  active=kids[1];
  await keepFocus(async()=>{kids.forEach(k=>k.isConnected=false);kids=[el("BUTTON",{"data-e":"a#1"},host),el("BUTTON",{"data-e":"a#2"},host)];active=body})();
  if(active!==kids[1])throw new Error("focus not put back on the same row");
  var note=el("INPUT",{id:"note"},null);note.value="Brock has";note.selectionStart=note.selectionEnd=9;active=note;
  globalThis.note2=el("INPUT",{id:"note"},null);
  await keepFocus(()=>{note.isConnected=false;active=body})();
  if(active!==note2||note2.value!=="Brock has"||note2.selectionStart!==9)throw new Error("typed text lost");
  const other=el("BUTTON",{id:"x"},null);active=kids[0];
  await keepFocus(()=>{kids[0].isConnected=false;active=other})();   // the player moved on: leave the focus alone
  if(active!==other)throw new Error("focus taken from where the player moved it");
  console.log("ok");
})().catch(e=>{console.error(e.message);process.exit(1)});
"""
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as t:
            t.write(js)
        self.addCleanup(os.remove, t.name)
        r = subprocess.run([node, t.name], capture_output=True, text=True, timeout=60, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr[-800:])


class Contrast(unittest.TestCase):
    """Every text colour the page gets from a palette reads at WCAG AA (4.5:1) on the surfaces it's used on."""

    def pairs(self, v):
        warn = skins.mix(v["--panel"], skins.STATUS_COLOURS["warn"], 0.12)
        surfaces = [v["--bg"], v["--panel"], v["--soft"], v["--well"], warn]
        out = [(t, s) for t in ("--ink", "--mute") for s in surfaces]
        out += [("--em", s) for s in (v["--bg"], v["--panel"], v["--soft"], warn)]
        out += [("--em2", s) for s in (v["--bg"], v["--panel"], v["--soft"])]
        out += [(t, s) for t in ("--hotink", "--red", "--gold", "--hpg", "--hpy", "--hpr", "--blue") for s in (v["--bg"], v["--panel"])]
        out += [("--barink", v["--bar"]), ("--barmute", v["--bar"]), ("--onem", v["--em"])]
        return [(t, v[t], s) for t, s in out]

    def check(self, v, what):
        for name, fg, bg in self.pairs(v):
            self.assertGreaterEqual(round(skins.contrast(fg, bg), 2), AA, f"{what}: {name} {fg} on {bg}")
        # the red buttons: white on --hot darkened 12% (button.pri in the page)
        self.assertGreaterEqual(skins.contrast("#ffffff", skins.mix(v["--hot"], "#000000", 0.12)), AA, what)

    def test_every_palette(self):
        for pid in skins.PALETTES:
            self.check(skins.page_css(skins.merged({"palette": pid})), pid)

    def test_pocket_grey_is_a_light_page(self):
        v = skins.page_css(skins.merged({"palette": "pocket"}))
        self.assertGreater(skins.luminance(v["--bg"]), 0.4)       # was the dark #2b2b2e under dark ink
        self.assertGreater(skins.luminance(v["--well"]), 0.4)     # inputs too
        self.assertLess(skins.luminance(v["--bar"]), 0.05)        # the top bar stays dark

    def test_custom_colours(self):
        """Colours picked by hand (Look ▾ custom) are nudged until they read, whatever they are."""
        rnd = random.Random(15)
        for i in range(300):
            custom = {k: "#%06x" % rnd.randrange(0x1000000) for k in skins.COLOUR_KEYS}
            self.check(skins.page_css(skins.merged({"palette": "dex", "custom": custom})), f"custom {custom}")

    def test_dex_is_unchanged(self):
        """The default look already passed; its colours stay exactly as they were."""
        v = skins.page_css(skins.merged({"palette": "dex"}))
        p = skins.PALETTES["dex"]
        self.assertEqual((v["--bg"], v["--panel"], v["--ink"], v["--mute"], v["--em"], v["--well"]),
                         (p["bg"], p["panel"], p["ink"], p["mute"], p["accent"], p["well"]))
        for k in ("--red", "--gold", "--hpg", "--hpy", "--hpr", "--blue"):
            self.assertEqual(v[k], css_root(page())[k], k)

    def test_first_paint_matches_the_default_look(self):
        """ui/index.html's :root is the Dex look until /api/theme answers: its text colours are page_css's."""
        root, v = css_root(page()), skins.page_css(skins.merged({"palette": "dex"}))
        for k in ("--ink", "--mute", "--em", "--hot", "--hotink", "--onem", "--barink", "--barmute", "--red", "--gold",
                  "--hpg", "--hpy", "--hpr", "--blue"):
            self.assertEqual(full_hex(root[k]), v[k], k)

    def test_text_uses_the_readable_colours(self):
        html = page()
        styles = "\n".join(re.findall(r"<style>(.*?)</style>", html, re.S))
        # red text is --hotink (--hot is for fills and borders); header text is --barink/--barmute on the dark bar
        self.assertNotRegex(html, r"(?<![-\w])color:var\(--hot[,)]")
        self.assertIn("button.pri,.btnlike{background:color-mix(in srgb,var(--hot) 88%,#000)", styles)
        self.assertRegex(styles, r"nav button\{[^}]*color:var\(--barmute\)")
        self.assertRegex(styles, r"header\{[^}]*color:var\(--barink\)")
        self.assertRegex(styles, r"\.chip\.on\{background:var\(--em\);color:var\(--onem\)")
        self.assertNotRegex(styles, r"\.ach:not\(\.on\)\{opacity")


@unittest.skipUnless(os.environ.get("IRONMON_AXE"), "browser sweep: set IRONMON_AXE=1 (needs node, playwright, axe-core)")
class AxeSweep(unittest.TestCase):
    """axe-core in headless Chromium: every tab and dialog at 1280 and 390 px, in every palette. No serious or
    critical finding. AXE_CORE can point at axe.min.js; otherwise node finds the axe-core package."""

    def test_no_serious_findings(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        find = subprocess.run([node, "-e", "console.log(require.resolve('axe-core/axe.min.js'))"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        axe = os.environ.get("AXE_CORE") or find.stdout.strip()
        if not axe or not os.path.exists(axe):
            self.skipTest("needs axe-core (npm install axe-core, or AXE_CORE=<path to axe.min.js>)")
        A = box.attempts
        saved = open(A.LOG_FILE, encoding="utf-8").read() if os.path.exists(A.LOG_FILE) else None
        self.addCleanup(self.put_back, A.LOG_FILE, saved)
        db, now = A.load(), time.time()
        gyms = ["Leader Roxanne", "Leader Brawly", "Leader Wattson", "Leader Flannery"]
        for i in range(1, 13):   # made-up attempts so the log, stats and recaps have something to show
            t, b = now - (13 - i) * 4 * 3600, i % 5
            r = A._new("emerald-kaizo", i, t)
            r.update(status="Died", starter=["Mudkip", "Treecko", "Torchic"][i % 3], badges=b, level=8 + 6 * b,
                     ended=t + 1500, playtime=1200 + 900 * b, furthest=gyms[b - 1] if b else None,
                     milestones=[{"name": m, "group": "Gym", "t": t + 60 * k} for k, m in enumerate(gyms[:b])],
                     killerTrainer=gyms[b] if b < 4 else "Leader Norman", cause="Crit")
            db["attempts"][r["id"]] = r
        A.save(db)
        port = box.start_server()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as t:
            json.dump({p: skins.page_css(skins.merged({"palette": p})) for p in skins.PALETTES}, t)
        self.addCleanup(os.remove, t.name)
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "axe_sweep.js")
        r = subprocess.run([node, script, f"http://127.0.0.1:{port}/", t.name, axe], capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
        if r.returncode == 2 and "Cannot find module 'playwright'" in r.stderr:
            self.skipTest("needs playwright for node")
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        found = json.loads(r.stdout.strip().splitlines()[-1])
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
