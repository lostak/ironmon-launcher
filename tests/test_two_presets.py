"""Presets on two pages (2026-12-27): "Your seed" has chips that set every option, the Mods tab has buttons that turn mods on.

Both were called data-preset, and the Mods tab's listener hears every click of the page: "Nothing random" under "Your
seed" also went looking for a mod preset. That failed when the Mods tab hadn't been opened yet, and would have switched
mods on or off for a preset of the same name. These run the page's own listener in node on both kinds of button.
"""
import json
import os
import re
import shutil
import subprocess
import unittest

import sandbox

box = sandbox.get()


def page():
    with open(os.path.join(box.root, "Launcher", "ui", "index.html"), encoding="utf-8") as f:
        return f.read()


class TwoKindsOfPresets(unittest.TestCase):
    def test_each_page_marks_its_own(self):
        text = page()
        self.assertEqual(len(re.findall(r'data-modpreset="', text)), 2)      # the chips and "Turn on" in the banner
        row = text[text.index("function presetRow("):text.index("async function applyPreset(")]
        self.assertNotIn('data-preset="', row)
        self.assertIn('class="chip" data-preset="', text)

    @unittest.skipUnless(shutil.which("node"), "node isn't installed")
    def test_a_seed_preset_never_reaches_the_mods(self):
        line = next(x for x in page().splitlines() if x.startswith("document.addEventListener(") and "applyPreset(" in x)
        js = """
          const went = []; let hear; const document = { addEventListener: (_, f) => { hear = f; } }; const applyPreset = (id) => went.push(id);
          // a button as the page draws it, and what closest() finds on it
          const button = (attr, id) => ({ dataset: { [attr.slice(5)]: id }, closest(sel) { const m = /^button\\[([\\w-]+)\\]$/.exec(sel); return m && m[1] === attr ? this : null; } });
          LINE
          hear({ target: button("data-preset", "blank") }); hear({ target: button("data-preset", "recommended") });
          const seed = went.length; hear({ target: button("data-modpreset", "recommended") });
          console.log(JSON.stringify([seed, went]));
        """.replace("\\\\", "\\").replace("LINE", line)
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [0, ["recommended"]])


if __name__ == "__main__":
    unittest.main()
