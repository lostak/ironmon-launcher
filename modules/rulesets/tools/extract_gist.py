"""Pulls the Gen 3 settings strings out of the raw settings gist copy (sources/settings_gist.md)."""
import re, sys, json


def _read(path, mode="r", **kw):
    with open(path, mode, **kw) as f:
        return f.read()


def _jload(path, **kw):
    with open(path, **kw) as f:
        return json.load(f)


def _jdump(obj, path, mode="w", indent=None, **kw):
    with open(path, mode, **kw) as f:
        json.dump(obj, f, indent=indent)
txt = _read(sys.argv[1], encoding="utf-8")
def section(title):
    i = txt.index("## " + title); j = txt.find("\n## ", i + 5)
    return txt[i:j if j > 0 else None]
out = {}
for fam, title in (("frlg", "FIRE RED / LEAF GREEN"), ("rse", "RUBY / SAPPHIRE / EMERALD")):
    sec = section(title)
    m = re.search(r"apply this settings string:\s*>\s*```\s*>\s*(\d{3}[A-Za-z0-9+/=]+)", sec)
    if m: out[f"{fam}_prereq60"] = m.group(1)
    block = sec[sec.index("#### Settings Strings"):]
    for label, s in re.findall(r"^(Standard|Ultimate|Kaizo|Super Kaizo|Survival|Doubles)\s*\n(\d{3}[A-Za-z0-9+/=]+)\s*$", block, re.M):
        out[f"{fam}_{label.lower().replace(' ', '')}"] = s
print(json.dumps(out, indent=1))
