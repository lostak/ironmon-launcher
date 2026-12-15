"""Horizontal bar charts as plain SVG, so the Stats tab and OBS can show them with no chart library.

    svg = svgchart.bars(compute.charts(rows)["deathsByLocation"], title="Deaths by location")
Colours are CSS variables (--ink, --mute, --em, --line) with the launcher's defaults as fallbacks, so the
chart follows the launcher's look when it's inlined in its page.
"""
from xml.sax.saxutils import escape

ROW, LABEL_W, BAR_W, PAD = 22, 190, 260, 8


def _clip(text, n=30):
    text = str(text)
    return text if len(text) <= n else text[:n - 1] + "…"


MIN_W = 260   # the phone layout: about 320 wide, so the text stays near its real size in a 390 px window


def bars(items, title="", width=None, empty="Nothing to show yet", show_title=True):
    """items: [{"label", "count"}]. Returns an SVG document (str).

    show_title=False leaves the title off the picture (it still names the chart for screen readers): for a page that
    already captions the chart, so it isn't titled twice.

    width: the default (500) fits a desktop panel. A narrower one (the Stats tab asks for 320 on a phone) gives the
    labels a smaller share and clips them sooner, so the chart isn't shrunk to unreadable text."""
    items = [i for i in items or [] if i.get("count") is not None]
    width = max(MIN_W, int(width or LABEL_W + BAR_W + 50))
    label_w = min(LABEL_W, round(width * 0.42))
    bar_w = width - label_w - 50
    clip = 30 if label_w >= LABEL_W else max(10, label_w // 7)
    top = 26 if title and show_title else PAD
    h = top + max(1, len(items)) * ROW + PAD
    hi = max([i["count"] for i in items] or [0])
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {h}" width="{width}" height="{h}" '
           f'role="img" aria-label="{escape(title or "chart", {chr(34): "&quot;"})}" '
           'font-family="Segoe UI, system-ui, sans-serif" font-size="12">']
    # the launcher's panel colour behind it, so the chart reads the same inlined or opened on its own
    out.append(f'<rect width="{width}" height="{h}" rx="4" fill="var(--panel, #1c1f26)"/>')
    if title and show_title:
        out.append(f'<text x="{PAD}" y="17" font-size="13" font-weight="600" fill="var(--ink, #e9e9ec)">{escape(title)}</text>')
    if not items:
        out.append(f'<text x="{PAD}" y="{top + 15}" fill="var(--mute, #959aa5)">{escape(empty)}</text>')
    for k, i in enumerate(items):
        y = top + k * ROW
        w = 0 if not hi else max(2, round(bar_w * i["count"] / hi)) if i["count"] else 0
        label = _clip(i.get("label", ""), clip)
        out.append(f'<text x="{label_w - 8}" y="{y + 15}" text-anchor="end" fill="var(--ink, #e9e9ec)">'
                   f'<title>{escape(str(i.get("label", "")))}</title>{escape(label)}</text>')
        out.append(f'<rect x="{label_w}" y="{y + 4}" width="{bar_w}" height="{ROW - 8}" rx="3" fill="var(--line, #2e333d)"/>')
        if w:
            out.append(f'<rect x="{label_w}" y="{y + 4}" width="{w}" height="{ROW - 8}" rx="3" fill="var(--em, #e8702a)"/>')
        out.append(f'<text x="{label_w + bar_w + 6}" y="{y + 15}" fill="var(--mute, #959aa5)">{i["count"]}</text>')
    out.append("</svg>")
    return "".join(out)
