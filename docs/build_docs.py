"""Builds the help: the ruleset pages (from the module manifests and rule files) and index.json.

    python docs\\build_docs.py          (from C:\\Users\\<you>\\Ironmon)

Hand-written pages live in docs\\pages\\. Pages named rules-*.md are generated, so edit this script
or the module rule files instead of those pages. The script also checks every link between pages
(page and #anchor) and every context link in index.json, and exits 1 if one is broken.
Python standard library only. It reads the modules and never writes to them.
"""
import datetime
import json
import os
import re
import sys

DOCS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(DOCS)
PAGES_DIR = os.path.join(DOCS, "pages")
MOD = os.path.join(ROOT, "modules")


def load(*parts):
    with open(os.path.join(MOD, *parts), encoding="utf-8") as f:
        return json.load(f)


GEN3_MANIFEST = load("rulesets", "manifest.json")
GEN3_RULES = load("rulesets", "rules", "rules.json")
GEN12_MANIFEST = load("gen12", "manifest.json")
GEN12_RULES = load("gen12", "rules", "rules.json")

MODES = ["standard", "ultimate", "kaizo", "survival", "superkaizo", "doubles"]
GEN3_GAMES = ["ruby", "sapphire", "emerald", "firered", "leafgreen"]
GEN12_GAMES = ["red", "blue", "yellow", "gold", "silver", "crystal"]
FAMILY_TITLES = {"rse": "Emerald, Ruby and Sapphire", "frlg": "FireRed and LeafGreen",
                 "gen1": "Red, Blue and Yellow", "gen2": "Gold, Silver and Crystal"}
PATCH_NAMES = {"smart_ai": "Smart AI patch", "pseudo_fluct_crystal": "pseudo-fluctuating growth patch",
               "pseudo_fluct_gen1": "pseudo-fluctuating growth patch"}

# ---------------------------------------------------------------- page list for index.json
# id -> (section, title, keywords, status). Rule pages are added below.
HAND_PAGES = [
    ("getting-started", "basics", "Getting started", ["start", "rom", "folder", "first", "setup", "patch", "attempt", "continue", "runs", "new run", "parallel", "several runs", "archive", "restore run", "save", "saveram", "crash", "original", "vanilla"], "ready"),
    ("readiness", "basics", "What the readiness messages mean", ["ready", "missing", "rom", "clean", "modified", "bad dump", "patch", "java", "60%", "source rom", "version"], "ready"),
    ("controls", "basics", "Controls", ["keys", "keyboard", "controller", "wasd", "new seed", "j k enter", "tracker buttons", "save state", "rules panel", "rules search", "backtick", "search rules", "change controls", "rebind", "bindings", "gamepad"], "ready"),
    ("speed-and-fullscreen", "basics", "Speed, fullscreen and looks", ["speed", "fast forward", "tab", "fullscreen", "f11", "tracker off", "look", "palette", "frame", "pop out", "screenshot"], "ready"),
    ("custom-ruleset", "rules", "Custom ruleset", ["custom", "pick", "random everything", "no rules", "presets", "options", "randomizer options", "seed options", "party faints"], "ready"),
    ("stats-and-overlay", "log", "Attempt log, stats and the stream overlay", ["log", "attempts", "cause", "recap", "csv", "backup", "saves backup", "stats", "streaks", "overlay", "obs", "stream"], "ready"),
    ("mods", "log", "Mods", ["mods", "patch", "ips", "bps", "ups", "extensions", "tracker extension", "smart ai", "faster emerald", "faster firered", "conflict", "legal", "mods folder", "lead follower", "following pokemon", "coverage", "boss level", "level planner", "timeline", "bizhawk add-on"], "ready"),
    ("troubleshooting", "help", "Troubleshooting", ["not responding", "frozen", "tracker disappeared", "lua console", "keys", "randomizer failed", "java", "overlay", "restore", "backup"], "ready"),
]
SECTIONS = [("basics", "Basics"), ("rules", "Rulesets"), ("log", "Log, stats and mods"), ("help", "Troubleshooting")]

# Places in the app that can open help directly ("?" buttons, error banners). Value: page or page#anchor.
CONTEXTS = {
    "play.start": "getting-started",
    "play.rom": "readiness#the-rom",
    "play.patch": "readiness#patches",
    "play.needs": "readiness#states",
    "play.prereq60": "readiness#the-60-source-rom-auto",
    "play.two_pass": "rules-overview#how-seeds-are-made",
    "readiness.state.ok": "readiness#states", "readiness.state.missing": "readiness#states",
    "readiness.state.auto": "readiness#states", "readiness.state.warn": "readiness#states",
    "readiness.state.error": "readiness#errors-and-warnings-about-the-ruleset",
    "readiness.item.rom": "readiness#the-rom", "readiness.item.patch": "readiness#patches",
    "readiness.item.settings": "readiness#settings-files", "readiness.item.source_rom": "readiness#the-60-source-rom-auto",
    "readiness.item.java": "readiness#tools", "readiness.item.randomizer": "readiness#tools",
    "readiness.item.emulator": "readiness#tools", "readiness.item.tracker": "readiness#tools",
    "readiness.item.ruleset": "readiness#errors-and-warnings-about-the-ruleset",
    "game.controls": "controls", "game.new_seed": "controls#new-seed-j--k--enter",
    "game.speed": "speed-and-fullscreen#speed", "game.fullscreen": "speed-and-fullscreen#game-fullscreen",
    "game.tracker_toggle": "speed-and-fullscreen#show-or-hide-the-tracker", "game.look": "speed-and-fullscreen#looks",
    "game.not_responding": "troubleshooting#bizhawk-says-not-responding-when-a-game-starts",
    "game.tracker_missing": "troubleshooting#the-tracker-disappeared",
    "console": "troubleshooting#the-tracker-disappeared",
    "error.bizhawk_running": "troubleshooting#bizhawk-is-open",
    "error.randomizer_failed": "troubleshooting#the-randomizer-failed",
    "error.java": "troubleshooting#the-randomizer-failed",
    "error.wrong_rom": "troubleshooting#doesnt-look-like-pokemon--or-wrong-rom",
    "error.wrong_patch": "troubleshooting#a-patch-is-for-a-different-revision-of-your-rom",
    "log": "stats-and-overlay#attempt-log-tab", "log.cause": "stats-and-overlay#attempt-log-tab",
    "log.backup": "stats-and-overlay#backups", "log.restore": "troubleshooting#getting-the-attempt-log-back",
    "stats": "stats-and-overlay#stats-tab", "stats.overlay": "stats-and-overlay#stream-overlay",
    "mods": "mods",
}
for _m in MODES:
    CONTEXTS[f"ruleset.{_m}"] = f"rules-{_m}"
CONTEXTS["ruleset.original"] = "rules-original"
CONTEXTS["ruleset.custom"] = "custom-ruleset"
GAME_ANCHORS = {}   # mode -> {game id: anchor of its Game notes heading}, filled while pages are built


# ---------------------------------------------------------------- helpers
def slug(text):
    """GitHub-style heading anchor."""
    s = re.sub(r"[*_`]", "", text).strip().lower()
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", "-")


def headings(md):
    out = []
    for line in md.splitlines():
        m = re.match(r"^(#{2,3}) (.+)$", line)
        if m:
            out.append({"id": slug(m.group(2)), "title": re.sub(r"[*`]", "", m.group(2)), "level": len(m.group(1))})
    return out


def first_paragraph(md):
    for block in md.split("\n\n"):
        b = block.strip()
        if b and not b.startswith(("#", "|", "-", ">", "`", "1.")):
            return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", re.sub(r"[*`]", "", " ".join(b.split())))
    return ""


def game_name(gid):
    return (GEN3_MANIFEST["games"].get(gid) or GEN12_MANIFEST["games"].get(gid))["name"]


def join_names(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# Wording in the module rule files that reads oddly inside the app's help
REWORD = {"Use the settings in this module.": "The app uses the official settings."}


def sentence(text):
    t = text.strip()
    for a, b in REWORD.items():
        t = t.replace(a, b).strip()
    return t if t.endswith((".", ".)", "!", "?")) else t + "."


def cap(s):
    return s[:1].upper() + s[1:]


def replaces(r):
    """The ids a rule replaces: "replaces" may be one id or a list."""
    x = r.get("replaces")
    return [x] if isinstance(x, str) else list(x or [])


def expand(rules_file, mode):
    """[(source mode name, [rule, ...])] in inherit order, with replaced rules left out."""
    modes = rules_file["modes"]
    chain = modes[mode]["inherits"] + [mode]
    replaced = {x for m in chain for r in modes[m]["rules"] for x in replaces(r)}
    # a core rule that every game family replaces with its own version (e.g. Gen 1 and Gen 2 "Banned items")
    # is shown once, in the game notes, not here as well
    by_family = [{x for r in lst if mode in r["modes"] for x in replaces(r)}
                 for lst in (rules_file.get("game_rules") or {}).values()]
    if by_family:
        replaced |= set.intersection(*by_family)
    titles = {r["id"]: r["title"] for m in chain for r in modes[m]["rules"]}
    out = []
    for m in chain:
        rules = []
        for r in modes[m]["rules"]:
            if r["id"] in replaced:
                continue
            note = "".join(f" *(Replaces \"{titles.get(x, x)}\".)*" for x in replaces(r))
            rules.append(f"- **{r['title']}.** {sentence(r['text'])}{note}")
        if rules:
            out.append((m, modes[m]["name"], rules))
    return out


def rules_section(rules_file, mode):
    """The ruleset's core rules (the same in every game of these generations)."""
    lines = []
    for m, name, rules in expand(rules_file, mode):
        lines += [f"### {'From ' + name if m != mode else name + ' rules' if m == 'standard' else name + ' adds'}", ""] + rules + [""]
    return lines


def game_rules(gid, mode):
    """[rule] from the game's family (or generation) rules that apply to this game and mode."""
    if gid in GEN3_MANIFEST["games"]:
        src, key = GEN3_RULES, GEN3_MANIFEST["games"][gid]["family"]
    else:
        src, key = GEN12_RULES, f"gen{GEN12_MANIFEST['games'][gid]['gen']}"
    return [r for r in src["game_rules"].get(key, []) if mode in r["modes"] and gid in r.get("games", [gid])]


def game_notes(mode, gids):
    """'## Game notes': one heading per group of games with the same notes. Returns (lines, {gid: anchor})."""
    groups = []          # [(names, body lines)]
    for gid in gids:
        g = GEN3_MANIFEST["games"].get(gid) or GEN12_MANIFEST["games"][gid]
        body = []
        if g.get("win_condition"):
            body.append(f"- **Win condition.** {sentence(g['win_condition'])}")
        for r in game_rules(gid, mode):
            if r["id"].endswith(".win") or r["id"].endswith(".win_rs"):
                continue                      # the manifest's win condition says the same
            title = r["title"].split(": ", 1)[1] if r["title"].startswith(GEN3_RULES["modes"][mode]["name"] + ": ") else r["title"]
            body.append(f"- **{title}.** {sentence(r['text'])}")
        for grp in groups:
            if grp[1] == body:
                grp[0].append(gid)
                break
        else:
            groups.append(([gid], body))
    lines = ["## Game notes", "",
             "Rules and details for one game only. Everything above applies to every game.", ""]
    anchors = {}
    for ids, body in groups:
        title = join_names(game_name(g) for g in ids)
        for g in ids:
            anchors[g] = slug(title)
        lines += [f"### {title}", ""] + (body or ["- Nothing extra for this game."]) + [""]
    return lines, anchors


def gen3_row(rs):
    status = rs["status"]
    label = {"official": "Official", "adapted": "Adapted: uses Emerald's settings", "unofficial": "Unofficial",
             "unsupported": "Not available"}.get(status, status)
    if status == "unsupported":
        return label, "No Smart AI patch exists for this game, so the app doesn't offer it."
    what = []
    for st in rs["steps"]:
        if st["kind"] == "patch":
            what.append(f"applies the {PATCH_NAMES.get(st['patch'].rsplit('_', 1)[0] if st['patch'].startswith('smart_ai') else st['patch'], 'required patch')} (you add the file)")
        elif st["output"] == "source_rom":
            what.append("builds the 60% Source ROM once")
    what.append("randomizes each seed")
    return label, cap(", ".join(what) + ".")


def gen12_row(gid, rs):
    label = "Official" if rs.get("official") else "Unofficial"
    what = [f"applies the {PATCH_NAMES.get(p, p)} (you add the file)" for p in rs.get("patches") or []]
    if rs.get("source_settings"):
        what.append("builds the 60% Source ROM once")
    what.append("randomizes each seed in two passes" if len(rs["steps"]) > 1 else "randomizes each seed")
    return label, cap(", ".join(what) + ".")


# ---------------------------------------------------------------- generated pages
def build_mode_page(mode):
    g3 = GEN3_RULES["modes"].get(mode)
    g12 = GEN12_RULES["modes"].get(mode)
    offered12 = [g for g in GEN12_GAMES if mode in GEN12_MANIFEST["games"][g]["rulesets"]]
    name = g3["name"]
    lines = [f"# {name}", "", g3["summary"], ""]
    if g3.get("status_note"):
        lines += [f"> **{'Unofficial' if not g3.get('official') else 'Note'}.** {g3['status_note']}", ""]
    lines += ["## Games and setup", "", "What the app does when it builds a seed for each game.", "",
              "| Game | Status | What the app does |", "| --- | --- | --- |"]
    for gid in GEN3_GAMES:
        rs = next(r for r in GEN3_MANIFEST["rulesets"] if r["id"] == f"{gid}-{mode}")
        label, what = gen3_row(rs)
        lines.append(f"| {game_name(gid)} | {label} | {what} |")
    for gid in offered12:
        label, what = gen12_row(gid, GEN12_MANIFEST["games"][gid]["rulesets"][mode])
        lines.append(f"| {game_name(gid)} | {label} | {what} |")
    if not offered12:
        lines += ["", f"{name} is a Gen 3 ruleset: the app doesn't offer it for Gen 1 and 2."]
    lines += [""]
    offered3 = [g for g in GEN3_GAMES
                if next(r for r in GEN3_MANIFEST["rulesets"] if r["id"] == f"{g}-{mode}")["status"] != "unsupported"]
    lines += ["## Rules for Gen 3 games", "",
              "Every Gen 3 game. Each ruleset builds on the ones before it. Places and trainers that only one game has "
              f"are under [Game notes](rules-{mode}.md#game-notes).", ""]
    lines += rules_section(GEN3_RULES, mode)
    if g12 and offered12:
        lines += ["## Rules for Gen 1 and 2 games", "",
                  "Every Gen 1 and 2 game. Rules for things these games don't have, such as abilities, are left out.", ""]
        lines += rules_section(GEN12_RULES, mode)
    notes, anchors = game_notes(mode, offered3 + offered12)
    GAME_ANCHORS[mode] = anchors
    lines += notes
    lines += ["## Sources", "",
              f"The rules are paraphrased from the official IronMon rules at [ironmon.gg](https://ironmon.gg) "
              f"(checked {GEN3_RULES['checked']}). Where this page and ironmon.gg disagree, ironmon.gg wins. "
              "See [Rulesets at a glance](rules-overview.md#sources) for the links.", ""]
    return "\n".join(lines)


def build_original_page():
    o = GEN3_RULES["modes"]["original"]
    games = [game_name(g) for g in GEN12_GAMES + GEN3_GAMES]
    lines = [f"# {o['name']}", "", o["summary"], "",
             "## What it does", "",
             f"Every game has it: {join_names(games)}.", "",
             "- The app opens your clean ROM exactly as it is. Nothing is randomized or patched, and there's no 60% "
             "Source ROM step, so it doesn't need Java or the randomizer.",
             "- No Ironmon rules apply: play however you like. Your runs are still logged on the Attempt log tab.",
             "", "## Win condition", "", "Beat the game's final boss:", ""]
    for gid in GEN12_GAMES + GEN3_GAMES:
        g = GEN3_MANIFEST["games"].get(gid) or GEN12_MANIFEST["games"][gid]
        if g.get("win_condition"):
            lines.append(f"- **{g['name']}:** {sentence(g['win_condition'])}")
    lines += ["", "For the Ironmon challenge, pick any other ruleset: see [Rulesets at a glance](rules-overview.md).", ""]
    return "\n".join(lines)


def build_overview():
    lines = ["# Rulesets at a glance", "",
             "Every ruleset shares the core Ironmon idea: a randomized game, one catch or kill per route, no shops, "
             "and permadeath. The harder rulesets add rules on top. Each one includes all the rules of the "
             "rulesets before it.", "",
             "| Ruleset | In short | Gen 3 | Gen 1 and 2 |", "| --- | --- | --- | --- |"]
    for mode in MODES:
        g3 = GEN3_RULES["modes"][mode]
        avail3 = [game_name(g) for g in GEN3_GAMES
                  if next(r for r in GEN3_MANIFEST["rulesets"] if r["id"] == f"{g}-{mode}")["status"] != "unsupported"]
        avail12 = [game_name(g) for g in GEN12_GAMES if mode in GEN12_MANIFEST["games"][g]["rulesets"]]
        lines.append(f"| [{g3['name']}](rules-{mode}.md) | {g3['summary']} | "
                     f"{'All five' if len(avail3) == 5 else join_names(avail3)} | {'All six' if len(avail12) == 6 else (join_names(avail12) if avail12 else 'Not offered')} |")
    lines.append(f"| [Original](rules-original.md) | {GEN3_RULES['modes']['original']['summary']} | All five | All six |")
    lines += ["", "## Which one to play", "",
              "- **New to Ironmon:** start with **Standard**, which gives you the most room for mistakes.",
              "- **The classic challenge:** **Kaizo**: one Pokemon at a time, catch only, and no healing items outside battle.",
              "- **Kaizo with some help:** **Survival** gives you 10 Pokemon Center heals, but boss trainers hold items.",
              "- **For experts:** **Super Kaizo** (smarter trainers, bigger gym teams) and **Kaizo Doubles** (every trainer battle is 2v2).",
              "- **Just the game:** **Original** plays your ROM unmodified, with no Ironmon rules.",
              "",
              "For Gen 1, the official list recommends **Yellow** over Red and Blue.", "",
              "## How seeds are made", "",
              "- **One pass:** most rulesets randomize your clean ROM once per attempt.",
              "- **60% level boost:** Kaizo and Survival in Ruby, Sapphire, Emerald, Gold, Silver and Crystal, and Emerald "
              "Super Kaizo, raise levels by 60%. The app builds a Source ROM once with +6%, then randomizes each seed "
              "from it with +50% (1.06 x 1.5 = 1.59).",
              "- **Two passes (Gen 1):** Red, Blue and Yellow have no suitable growth rate, so each seed is randomized "
              "twice with two settings files. The app does both.",
              "- **Patches:** Super Kaizo needs a Smart AI patch, and Crystal needs a growth patch. You add the file, and "
              "the app applies it to a copy. See [Getting started](getting-started.md#patches-some-rulesets-need).", "",
              "## Sources", ""]
    for key, url in {**GEN3_RULES["sources"], **GEN12_RULES["sources"]}.items():
        label = {"primary": "ironmon.gg: the official IronMon rules (the primary source)",
                 "rules": "IronMon rules gist (where ironmon.gg leads)", "settings": "Ironmon randomizer settings", "superkaizo": "Super Kaizo IronMON",
                 "banned_moves": "Banned moves list", "legendaries": "Legendary Pokemon list",
                 "gen1_kaizo": "Gen 1 Kaizo ruleset", "gen1_survival": "Gen 1 Survival ruleset",
                 "gen1_superkaizo": "Gen 1 Super Kaizo ruleset"}.get(key, key)
        lines.append(f"- [{label}]({url})")
    lines += ["", "The rule text in this help is a plain-language summary. If something here disagrees with the "
              "official rules, the official rules win.", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- index + checks
def main():
    generated = {"rules-overview": ("Rulesets at a glance", build_overview(),
                                    ["rules", "rulesets", "which", "standard", "kaizo", "60%", "two passes"])}
    for mode in MODES:
        nm = GEN3_RULES["modes"][mode]["name"]
        generated[f"rules-{mode}"] = (f"{nm} rules", build_mode_page(mode), ["rules", mode, nm.lower()])
    generated["rules-original"] = ("Original (unmodified game)", build_original_page(),
                                   ["original", "vanilla", "unmodified", "no randomizer", "normal game"])
    for pid, (_, md, _) in generated.items():
        with open(os.path.join(PAGES_DIR, pid + ".md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(md)

    for mode, anchors in GAME_ANCHORS.items():
        for gid, anchor in anchors.items():
            CONTEXTS[f"ruleset.{mode}.{gid}"] = f"rules-{mode}#{anchor}"
    pages, texts = {}, {}
    for pid, section, title, kw, status in HAND_PAGES:
        with open(os.path.join(PAGES_DIR, pid + ".md"), encoding="utf-8") as f:
            texts[pid] = f.read()
        pages[pid] = {"title": title, "section": section, "status": status, "keywords": kw}
    for pid, (title, md, kw) in generated.items():
        texts[pid] = md
        pages[pid] = {"title": title, "section": "rules", "status": "ready", "keywords": kw, "generated": True}
    for pid, p in pages.items():
        p["file"] = f"pages/{pid}.md"
        p["summary"] = first_paragraph(texts[pid].split("\n", 1)[1])
        p["headings"] = headings(texts[pid])

    errors = []
    anchors = {pid: {h["id"] for h in p["headings"]} for pid, p in pages.items()}

    def check(target, where):
        page, _, anchor = target.partition("#")
        page = page[:-3] if page.endswith(".md") else page
        if page not in pages:
            errors.append(f"{where}: no page {page!r}")
        elif anchor and anchor not in anchors[page]:
            errors.append(f"{where}: no heading #{anchor} in {page}")

    for pid, md in texts.items():
        for target in re.findall(r"\]\(([^)]+)\)", md):
            if not target.startswith(("http://", "https://")):
                check(target, pid)
    for ctx, target in CONTEXTS.items():
        check(target, f"context {ctx}")

    order = ["rules-overview"] + [f"rules-{m}" for m in MODES] + ["rules-original"]
    index = {
        "schema": 1,
        "title": "Ironmon help",
        "generated": datetime.date.today().isoformat(),
        "start": "getting-started",
        "link_format": "Links inside pages are '<page>.md' or '<page>.md#<heading id>'; <page> is a key of 'pages'.",
        "sections": [{"id": sid, "title": st,
                      "pages": order if sid == "rules" else [p[0] for p in HAND_PAGES if p[1] == sid]}
                     for sid, st in SECTIONS],
        "pages": pages,
        "contexts": CONTEXTS,
    }
    with open(os.path.join(DOCS, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"{len(pages)} pages ({len(generated)} generated), {len(CONTEXTS)} contexts -> docs\\index.json")
    if errors:
        print("Broken links:\n  " + "\n  ".join(errors))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
