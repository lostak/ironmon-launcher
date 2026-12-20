"""Pixel font (app/pixfont.py): the 5x7 glyph file, the Tk PhotoImage drawing and the page's pixSvg twin.
Tk is faked with a recording PhotoImage, so no real window is built; the glyph file is read from the real assets."""
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

import sandbox

box = sandbox.get()
from app import pixfont  # noqa: E402

I_GLYPH = ".###...#....#....#....#....#...###."


class FakePhotoImage:
    made = 0          # how many images were constructed (reset by each test)

    def __init__(self, width, height):
        FakePhotoImage.made += 1
        self.width = width
        self.height = height
        self.puts = []

    def put(self, colour, to):
        self.puts.append((colour, to))


def fake_tk():
    fake = types.ModuleType("tkinter")
    fake.PhotoImage = FakePhotoImage
    return fake


def page_html_path():
    launcher = os.path.dirname(os.path.dirname(os.path.abspath(pixfont.__file__)))
    return os.path.join(launcher, "ui", "index.html")


class FontTestCase(unittest.TestCase):
    def setUp(self):
        self._saved_glyphs = pixfont._glyphs
        self._saved_cache = dict(pixfont._cache)
        pixfont._cache.clear()
        FakePhotoImage.made = 0

    def tearDown(self):
        pixfont._glyphs = self._saved_glyphs
        pixfont._cache.clear()
        pixfont._cache.update(self._saved_cache)

    def img(self, *args, **kwargs):
        with mock.patch.dict(sys.modules, {"tkinter": fake_tk()}):
            return pixfont.image(*args, **kwargs)


class GlyphFile(FontTestCase):
    def setUp(self):
        super().setUp()
        pixfont._glyphs = None

    def real_json(self):
        with open(pixfont._FILE, encoding="utf-8") as f:
            return json.load(f)

    def test_real_file_has_core_glyphs(self):
        g = pixfont.glyphs()
        for ch in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ ?":
            self.assertIn(ch, g)

    def test_every_glyph_is_35_dots_and_hashes(self):
        for ch, glyph in pixfont.glyphs().items():
            self.assertEqual(len(glyph), 35, ch)
            self.assertTrue(set(glyph) <= {"#", "."}, ch)

    def test_space_has_no_ink(self):
        self.assertNotIn("#", pixfont.glyphs()[" "])

    def test_json_dimensions(self):
        data = self.real_json()
        self.assertEqual(data["w"], 5)
        self.assertEqual(data["h"], 7)

    def test_I_glyph_matches_expected(self):
        self.assertEqual(pixfont.glyphs()["I"], I_GLYPH)

    def test_loaded_once(self):
        first = pixfont.glyphs()
        second = pixfont.glyphs()
        self.assertIs(first, second)

    def _with_file(self, path):
        pixfont._glyphs = None
        with mock.patch.object(pixfont, "_FILE", path):
            return pixfont.glyphs()

    def _temp_dir(self):
        d = tempfile.mkdtemp(prefix="pixfont-test-")
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def test_missing_file_gives_empty(self):
        missing = os.path.join(self._temp_dir(), "does-not-exist.json")
        self.assertEqual(self._with_file(missing), {})

    def test_broken_json_gives_empty(self):
        path = os.path.join(self._temp_dir(), "pixfont.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(self._with_file(path), {})

    def test_missing_glyphs_key_gives_empty(self):
        path = os.path.join(self._temp_dir(), "pixfont.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"w": 5}, f)
        self.assertEqual(self._with_file(path), {})


class Size(FontTestCase):
    def test_single_char(self):
        self.assertEqual(pixfont.size("A"), (10, 14))

    def test_two_chars(self):
        self.assertEqual(pixfont.size("AB"), (22, 14))

    def test_scale_three(self):
        self.assertEqual(pixfont.size("IRONMON", 3), (123, 21))

    def test_empty_is_never_zero(self):
        self.assertEqual(pixfont.size("", 2), (2, 14))

    def test_scale_one(self):
        self.assertEqual(pixfont.size("SPEED", 1), (29, 7))


class Image(FontTestCase):
    def setUp(self):
        super().setUp()
        pixfont._glyphs = None      # use the real glyph file unless a test sets its own

    def test_scale_one_draws_each_hash_as_one_dot(self):
        im = self.img("I", "#fff", 1)
        self.assertEqual((im.width, im.height), (5, 7))
        expected = {(i % 5, i // 5, i % 5 + 1, i // 5 + 1) for i, c in enumerate(I_GLYPH) if c == "#"}
        self.assertEqual({to for _, to in im.puts}, expected)
        self.assertTrue(all(colour == "#fff" for colour, _ in im.puts))
        self.assertEqual(len(im.puts), I_GLYPH.count("#"))
        self.assertEqual(len(im.puts), 11)

    def test_scale_two_draws_two_by_two_blocks(self):
        im = self.img("I", "#fff", 2)
        self.assertEqual((im.width, im.height), (10, 14))
        expected = [
            ("#fff", (2 * (i % 5), 2 * (i // 5), 2 * (i % 5) + 2, 2 * (i // 5) + 2))
            for i, c in enumerate(I_GLYPH) if c == "#"
        ]
        self.assertEqual(im.puts, expected)

    def test_second_char_offset_by_six_times_scale(self):
        pixfont._glyphs = {"A": "#" + "." * 34, "B": "#" + "." * 34}
        im = self.img("AB", "red", 2)
        self.assertEqual(im.puts, [("red", (0, 0, 2, 2)), ("red", (12, 0, 14, 2))])

    def test_shadow_is_drawn_first_and_padded(self):
        pixfont._glyphs = {"A": "#" + "." * 34}
        im = self.img("A", "red", 2, shadow="black")
        self.assertEqual((im.width, im.height), (12, 16))
        self.assertEqual(im.puts, [("black", (2, 2, 4, 4)), ("red", (0, 0, 2, 2))])

    def test_lower_case_is_upper_cased(self):
        a = self.img("i", "#fff", 1)
        b = self.img("I", "#fff", 1)
        self.assertIs(a, b)
        self.assertEqual(FakePhotoImage.made, 1)

    def test_non_string_text_is_stringified(self):
        pixfont._glyphs = {"4": "#" + "." * 34, "2": "." + "#" + "." * 33}
        im = self.img(42, "red", 1)
        self.assertEqual(im.puts, [("red", (0, 0, 1, 1)), ("red", (7, 0, 8, 1))])

    def test_unknown_char_falls_back_to_question_mark(self):
        unknown = self.img("~", "#fff", 1)
        question = self.img("?", "#fff", 1)
        self.assertGreater(len(question.puts), 0)
        self.assertEqual(unknown.puts, question.puts)

    def test_no_question_mark_gives_blank_image(self):
        pixfont._glyphs = {}
        im = self.img("Z", "red", 1)
        self.assertEqual((im.width, im.height), (5, 7))
        self.assertEqual(im.puts, [])

    def test_cache_same_args_reuses_image(self):
        a = self.img("I", "#fff", 2)
        b = self.img("I", "#fff", 2)
        self.assertIs(a, b)
        self.assertEqual(FakePhotoImage.made, 1)

    def test_cache_key_includes_fg_scale_and_shadow(self):
        base = self.img("I", "#fff", 2)
        self.assertIsNot(base, self.img("I", "#000", 2))
        self.assertIsNot(base, self.img("I", "#fff", 1))
        self.assertIsNot(base, self.img("I", "#fff", 2, shadow="black"))

    def test_middle_dot_draws_one_dot_at_2_3(self):
        self.assertIn("·", pixfont.glyphs())
        im = self.img("·", "red", 1)
        self.assertEqual(im.puts, [("red", (2, 3, 3, 4))])


class PageParity(FontTestCase):
    def setUp(self):
        super().setUp()
        with open(page_html_path(), encoding="utf-8") as f:
            self.html = f.read()
        start = self.html.index("function pixSvg")
        end = self.html.index("function pixText", start)
        self.pix_svg = self.html[start:end]

    def test_page_svg_uses_same_fallback(self):
        self.assertIn('PIXG["?"]', self.pix_svg)

    def test_page_svg_uses_same_advance(self):
        self.assertIn("x+=6", self.pix_svg)

    def test_page_svg_uses_same_width_rule(self):
        self.assertIn("Math.max(1,x-1)", self.pix_svg)

    def test_page_svg_is_five_wide(self):
        self.assertIn("i%5", self.pix_svg)

    def test_page_fetches_font_file(self):
        self.assertIn('fetch("/assets/pixfont.json")', self.html)


if __name__ == "__main__":
    unittest.main()
