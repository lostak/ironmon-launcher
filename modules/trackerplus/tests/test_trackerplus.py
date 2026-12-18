"""Run from modules/trackerplus:  python -m unittest discover -s tests -v

The extensions run in BizHawk's own Lua 5.4 against a mock of the Tracker (tests/mock_tracker.lua). A static
check also confirms every Tracker function and field they use exists in the installed Ironmon Tracker.
"""
import json, os, re, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXT = os.path.join(ROOT, "extensions")
TRACKER = os.path.abspath(os.path.join(ROOT, "..", "..", "Ironmon-Tracker", "ironmon_tracker"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import lua_run  # noqa: E402

LIB = lua_run.find_lua()


def lua_path(p):
    return p.replace("\\", "/")


class LuaCase(unittest.TestCase):
    def setUp(self):
        if LIB is None:
            self.skipTest("BizHawk's lua54.dll not found")
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, "extensions"))

    def tearDown(self):
        if LIB is not None:
            self.tmp.cleanup()

    def lua(self, body):
        """Runs body after the mock; body must return a string (or nothing). Raises on Lua errors."""
        code = (f'local mock = assert(loadfile("{lua_path(os.path.join(HERE, "mock_tracker.lua"))}"))\n'
                f'mock("{lua_path(self.tmp.name)}")\n'
                f'local EXT = "{lua_path(EXT)}"\n' + body)
        status, out = lua_run.run(LIB, code)
        if status != "ok":
            self.fail(out)
        return out


class TestBossCheck(LuaCase):
    def test_level_math_matches_measured_roms(self):
        # measured on real ROMs (modules/mods INTEGRATION.md): Roxanne's ace 15 -> 16 (prereq) -> 24 (Kaizo),
        # a 58 becomes 61 with the prereq pass and 65 when the prereq is applied twice
        out = self.lua('''
            local b = loadExtension(EXT .. "/TPBossCheck.lua")
            return table.concat({ b.applyModifiers(15, {6}), b.applyModifiers(15, {6, 50}), b.applyModifiers(58, {6}),
                b.applyModifiers(58, {6, 6}), b.applyModifiers(90, {50}), b.applyModifiers(15, {}) }, ",")''')
        self.assertEqual(out, "16,24,61,65,100,15")

    def test_detect_mode(self):
        cases = {r"C:\\Ironmon\\Launcher\\data\\settings\\Emerald Kaizo.rnqs": "kaizo", "RSE Kaizo.rnqs": "kaizo",
                 "FRLG Super Kaizo.rnqs": "superkaizo", "Emerald Kaizo Doubles.rnqs": "doubles",
                 "Emerald 60 Prereq.rnqs": "nil", "RSE Survival.rnqs": "survival", "FireRed Ultimate.rnqs": "ultimate",
                 "Emerald Standard.rnqs": "standard", "random.rnqs": "nil", "": "nil"}
        body = 'local b = loadExtension(EXT .. "/TPBossCheck.lua")\nlocal out = {}\n'
        for path in cases:
            body += f'table.insert(out, tostring(b.detectMode("{path}")))\n'
        body += 'return table.concat(out, ",")'
        self.assertEqual(self.lua(body).split(","), list(cases.values()))

    def test_next_boss_order_and_lines(self):
        out = self.lua('''
            local b = loadExtension(EXT .. "/TPBossCheck.lua")
            local beaten = { [265] = true, [266] = true }
            local boss = b.nextBoss("emerald", function(id) return beaten[id] end)
            local mods = b.modifiersFor("emerald", "kaizo")
            local l = b.describe(boss, mods, "kaizo", 30)
            local all = b.nextBoss("frlg", function(id) return id < 1000 end)
            local champ = b.nextBoss("frlg", function(id) return id ~= 438 and id ~= 439 and id ~= 440 end)
            local beatOne = b.nextBoss("frlg", function(id) return id ~= 439 and id ~= 440 end)
            return table.concat({ boss.label, l[1], l[2], tostring(all), champ.label, tostring(beatOne) }, "|")''')
        label, l1, l2, all_, champ, beat_one = out.split("|")
        self.assertEqual(label, "Leader Wattson")
        self.assertEqual(l1, "Next: Leader Wattson")
        self.assertEqual(l2, "Ace ~Lv 38, you 30 (-8)")        # 24 -> 25 (+6%) -> 38 (+50%)
        self.assertEqual(all_, "nil")
        self.assertEqual(champ, "Champion (your rival)")
        self.assertEqual(beat_one, "nil")                     # any of the three rival champions counts

    def test_every_line_fits_the_info_box(self):
        out = self.lua('''
            local b = loadExtension(EXT .. "/TPBossCheck.lua")
            local D = b._data()
            local longest, worst = 0, ""
            for fam, list in pairs(D.families) do
                for _, mode in ipairs({ "standard", "kaizo", "survival", "vanilla", "unknown" }) do
                    local mods = b.modifiersFor(fam, mode)
                    for _, boss in ipairs(list) do
                        for _, line in ipairs(b.describe(boss, mods, mode, 100)) do
                            if #line > longest then longest, worst = #line, line end
                        end
                    end
                end
            end
            return longest .. "|" .. worst''')
        n, worst = out.split("|", 1)
        self.assertLessEqual(int(n), 34, worst)

    def test_unknown_ruleset_shows_vanilla_and_option_hides_ace(self):
        out = self.lua('''
            local b = loadExtension(EXT .. "/TPBossCheck.lua")
            local boss = b.nextBoss("rs", function() return false end)
            local mods = b.modifiersFor("rs", nil)
            local a = b.describe(boss, mods, nil, 0)
            local v = b.describe(boss, b.modifiersFor("rs", "vanilla"), "vanilla", 0)
            b._settings.showAce = false
            local h = b.describe(boss, mods, nil, 12)
            return table.concat({ a[2], v[2], h[2] }, "|")''')
        self.assertEqual(out, "Vanilla ace Lv 15|Ace Lv 15|Rustboro City")

    def test_carousel_lifecycle_and_drawing(self):
        out = self.lua('''
            Options.FILES["Settings File"] = "D:/x/Emerald Kaizo.rnqs"
            PARTY[1] = { level = 20, pokemonID = 1, personality = 5 }
            local b = loadExtension(EXT .. "/TPBossCheck.lua")
            local p = loadExtension(EXT .. "/TPLevelPlanner.lua")
            b.startup(); p.startup()
            local idxB, idxP = #TrackerScreen.CarouselItems - 1, #TrackerScreen.CarouselItems
            local item = TrackerScreen.CarouselItems[idxB]
            local shows = tostring(item:canShow())
            IN_BATTLE = true
            local showsInBattle = tostring(item:canShow())
            IN_BATTLE = false
            TrackerScreen.carouselIndex = idxB
            b.afterRedraw()
            local drawn = (DRAWN[1] or {}).text .. " / " .. (DRAWN[2] or {}).text
            b.unload()  -- not the last item: leaves a stub so the list stays contiguous
            local stub = TrackerScreen.CarouselItems[idxB]
            local after = #TrackerScreen.CarouselItems .. "," .. tostring(stub:canShow()) .. "," .. TrackerScreen.carouselIndex
            p.unload()
            return table.concat({ idxB, idxP, shows, showsInBattle, drawn, after, #TrackerScreen.CarouselItems }, "|")''')
        idx_b, idx_p, shows, shows_battle, drawn, after, final_len = out.split("|")
        self.assertEqual((idx_b, idx_p), ("9", "10"))
        self.assertEqual((shows, shows_battle), ("true", "false"))
        self.assertEqual(drawn, "Next: Leader Roxanne / Ace ~Lv 24, you 20 (-4)")
        self.assertEqual(after, "10,false,1")
        self.assertEqual(final_len, "9")

    def test_options_saved(self):
        out = self.lua('''
            EXT_SETTINGS.mode = "survival"; EXT_SETTINGS.showAce = "false"
            local b = loadExtension(EXT .. "/TPBossCheck.lua")
            b.startup()
            return b._settings.mode .. "," .. tostring(b._settings.showAce)''')
        self.assertEqual(out, "survival,false")

    def test_generated_data_matches_json_and_pret(self):
        with open(os.path.join(ROOT, "data", "bosses.json"), encoding="utf-8") as f:
            data = json.load(f)
        out = self.lua('''
            local b = loadExtension(EXT .. "/TPBossCheck.lua")
            local D = b._data()
            local parts = {}
            for _, fam in ipairs({ "emerald", "rs", "frlg" }) do
                for _, boss in ipairs(D.families[fam]) do table.insert(parts, fam .. ":" .. boss.ids[1] .. ":" .. boss.ace) end
            end
            return table.concat(parts, ",")''')
        expected = ",".join(f"{fam}:{b['ids'][0]}:{b['ace']}" for fam in ("emerald", "rs", "frlg") for b in data["families"][fam])
        self.assertEqual(out, expected)
        em = {b["label"]: b["ace"] for b in data["families"]["emerald"]}
        self.assertEqual((em["Leader Roxanne"], em["Champion Wallace"]), (15, 58))
        self.assertEqual(data["modifiers"]["emerald"]["kaizo"], [6, 50])


class TestLevelPlanner(LuaCase):
    def test_describe(self):
        out = self.lua('''
            local p = loadExtension(EXT .. "/TPLevelPlanner.lua")
            local thunder = { abbreviation = "THUNDER", short = { "Thunder" } }
            local branch = { abbreviation = "30/WTR", short = { "Lv.30", "Water" } }
            local none = { abbreviation = "---", short = { "---" } }
            local stone = { abbreviation = "STONE", short = { "Thunder", "Water", "Fire", "Sun", "Moon" } }
            local rows = {
                p.describe({ level = 18, currentExp = 158, totalExp = 500 }, "20", { 5, 12, 21, 30 }),
                p.describe({ level = 20, currentExp = 0, totalExp = 600 }, "20", { 5, 12 }),
                p.describe({ level = 20, currentExp = 0, totalExp = 600 }, thunder, { 25 }),
                p.describe({ level = 20, currentExp = 0, totalExp = 600 }, branch, {}),
                p.describe({ level = 20, currentExp = 0, totalExp = 600 }, none, { 22 }),
                p.describe({ level = 20, currentExp = 0, totalExp = 600 }, stone, { 22 }),
                p.describe({ level = 100, currentExp = 0, totalExp = 0 }, none, {}),
                p.describe(nil),
            }
            local out = {}
            for _, r in ipairs(rows) do table.insert(out, r[1] .. " / " .. r[2]) end
            return table.concat(out, "|")''')
        self.assertEqual(out.split("|"), [
            "Lv 18: 342 exp to Lv 19 / Evolves Lv 20, move Lv 21",
            "Lv 20: 600 exp to Lv 21 / Can evolve now, no more moves",
            "Lv 20: 600 exp to Lv 21 / Evo: Thunder, move Lv 25",
            "Lv 20: 600 exp to Lv 21 / Evo: Lv.30/Water, no more moves",
            "Lv 20: 600 exp to Lv 21 / move Lv 22",
            "Lv 20: 600 exp to Lv 21 / Evo: Stone, move Lv 22",
            "Lv 100: max level / no more moves",
            "Level Planner: / no Pokemon in your party yet",
        ])

    def test_reads_tracker_data(self):
        out = self.lua('''
            PokemonData.Pokemon[258] = { name = "Mudkip", evolution = "16", movelvls = { { 6, 10, 15, 19 }, { 7 } } }
            PARTY[1] = { level = 12, pokemonID = 258, currentExp = 50, totalExp = 210, personality = 1 }
            local p = loadExtension(EXT .. "/TPLevelPlanner.lua")
            local l = p.getLines()
            return l[1] .. " / " .. l[2]''')
        self.assertEqual(out, "Lv 12: 160 exp to Lv 13 / Evolves Lv 16, move Lv 15")


class TestTimeline(LuaCase):
    def test_diff_events(self):
        out = self.lua('''
            local t = loadExtension(EXT .. "/TPTimeline.lua")
            local function st(badges, lead, enemy) return { badges = badges, lead = lead, enemyName = enemy } end
            local b0 = { false, false, false, false, false, false, false, false }
            local b1 = { true, false, false, false, false, false, false, false }
            local mudkip = { personality = 7, pokemonID = 258, name = "Mudkip", level = 15, curHP = 40 }
            local mudkip16 = { personality = 7, pokemonID = 259, name = "Marshtomp", level = 16, curHP = 40 }
            local fainted = { personality = 7, pokemonID = 259, name = "Marshtomp", level = 16, curHP = 0 }
            local pivot = { personality = 9, pokemonID = 300, name = "Skitty", level = 12, curHP = 30 }
            local out = {}
            for _, e in ipairs(t.diff(st(b0, mudkip), st(b1, mudkip16))) do table.insert(out, e.kind .. ":" .. e.text) end
            for _, e in ipairs(t.diff(st(b1, mudkip16), st(b1, fainted, "Nosepass Lv 24"))) do table.insert(out, e.kind .. ":" .. e.text) end
            for _, e in ipairs(t.diff(st(b1, fainted), st(b1, pivot))) do table.insert(out, e.kind .. ":" .. e.text) end
            table.insert(out, #t.diff(nil, st(b1, pivot)))
            table.insert(out, #t.diff(st(b1, nil), st(b1, pivot)))  -- first Pokemon: the run start covers it
            return table.concat(out, "|")''')
        self.assertEqual(out.split("|"), [
            "badge:Badge 1 earned", "evolve:Mudkip evolved into Marshtomp", "level:Marshtomp reached Lv 16",
            "faint:Marshtomp fainted to Nosepass Lv 24", "lead:New lead: Skitty Lv 12", "0", "0"])

    def test_loading_a_save_is_not_an_event(self):
        out = self.lua('''
            local t = loadExtension(EXT .. "/TPTimeline.lua")
            local b0 = { false, false, false, false, false, false, false, false }
            local b1 = { true, false, false, false, false, false, false, false }
            local lead = { personality = 7, pokemonID = 258, name = "Mudkip", level = 15, curHP = 40 }
            local out = {}
            -- before the save loads: tracked run, but no party and no badges in memory yet
            local ev, last = t.step(nil, { badges = b0, lead = nil })
            table.insert(out, #ev .. tostring(last))
            ev, last = t.step(last, { badges = b1, lead = lead })            -- the save is in: baseline only
            table.insert(out, #ev)
            ev, last = t.step({ badges = b0, lead = lead }, { badges = b0, lead = nil })   -- back at the title screen
            table.insert(out, #ev .. tostring(last))
            ev = t.step({ badges = b0, lead = lead }, { badges = b1, lead = lead })        -- a real badge still counts
            table.insert(out, ev[1].text)
            -- FRLG's intro shows the party before the save's badges load; the badges then appear on an ordinary map
            ev = t.step({ badges = b0, lead = lead }, { badges = b1, lead = lead, badgeMap = false })
            table.insert(out, #ev)
            ev = t.step({ badges = b0, lead = lead }, { badges = b1, lead = lead, badgeMap = true })   -- in the gym
            table.insert(out, ev[1].text)
            return table.concat(out, "|")''')
        self.assertEqual(out.split("|"), ["0nil", "0", "0nil", "Badge 1 earned", "0", "Badge 1 earned"])

    def test_badges_read_from_memory(self):
        out = self.lua('''
            local t = loadExtension(EXT .. "/TPTimeline.lua")
            BADGES[1] = false                                   -- the Tracker's badge list hasn't refreshed yet
            local function row(b) local s = "" for i = 1, 8 do s = s .. (b[i] and "1" or "0") end return s end
            local fallback = row(t.badgesNow())                 -- no Program.readBadgeBits: the Tracker's list
            Program.readBadgeBits = function() return 5 end     -- badges 1 and 3 in memory
            local mem = row(t.badgesNow())
            Program.readBadgeBits = function() error("bad read") end
            local failed = row(t.badgesNow())
            Program.readBadgeBits = nil
            return table.concat({ fallback, mem, failed }, "|")''')
        self.assertEqual(out, "00000000|10100000|00000000")

    def test_boss_event_filter(self):
        out = self.lua('''
            local t = loadExtension(EXT .. "/TPTimeline.lua")
            local a = t.bossEvent(1, "Gym", "LEADER", "ROXANNE")
            local b = t.bossEvent(2, "Gym", "LEADER", "ROXANNE")
            local c = t.bossEvent(1, nil, "YOUNGSTER", "CALVIN")
            local d = t.bossEvent(1, "Elite 4", "", "")
            return table.concat({ a.text, tostring(b), tostring(c), d.text }, "|")''')
        self.assertEqual(out, "Beat LEADER ROXANNE|nil|nil|Beat Elite 4")

    def test_serialize_parse_page_and_time(self):
        out = self.lua('''
            local t = loadExtension(EXT .. "/TPTimeline.lua")
            local run = { id = "h-1", events = {} }
            for i = 1, 25 do table.insert(run.events, { t = i * 60, lv = i, kind = "level", text = "L\\t" .. i }) end
            local back = t.parse(t.serialize(run))
            local page1, pages = t.page(back.events, 1, 11)
            local page3 = t.page(back.events, 3, 11)
            return table.concat({ back.id, #back.events, back.events[3].text, page1[1].lv, pages, #page3, page3[#page3].lv,
                t.formatTime(3725), t.formatTime(0), t.fit("abcdefghij", 6) }, "|")''')
        self.assertEqual(out, "h-1|25|L 3|25|3|3|1|1:02:05|0:00:00|abcde.")

    def test_run_lifecycle_and_files(self):
        out = self.lua('''
            PokemonData.Pokemon[258] = { name = "Mudkip" }
            PokemonData.Pokemon[259] = { name = "Marshtomp" }
            PARTY[1] = { personality = 7, pokemonID = 258, level = 15, curHP = 40 }
            Tracker.Data.trainerID = 111
            Tracker.Data.playtime = 100
            local t = loadExtension(EXT .. "/TPTimeline.lua")
            t.startup()
            t.afterProgramDataUpdate()                       -- run starts
            BADGES[1] = true
            Tracker.Data.playtime = 200
            PARTY[1] = { personality = 7, pokemonID = 259, level = 16, curHP = 40 }
            t.afterProgramDataUpdate()                       -- badge, evolve, level
            OPPONENT = 265; OUTCOME = 1
            TRAINER_INFO[265] = { class = { group = "Gym" } }
            TRAINER_GAME[265] = { trainerClass = "LEADER", trainerName = "ROXANNE" }
            t.afterBattleEnds()
            local first = #t._run().events
            -- a new seed: another trainer id. The old run is kept as TPTimeline_previous.txt
            Tracker.Data.trainerID = 222
            t.afterProgramDataUpdate()
            local f = io.open(FileManager.prependDir("extensions/TPTimeline_previous.txt"))
            local prev = f:read("*a"); f:close()
            -- a restart reloads the current run from disk
            local t2 = loadExtension(EXT .. "/TPTimeline.lua")
            t2.startup()
            local kinds = {}
            for _, e in ipairs(t._run().events) do table.insert(kinds, e.kind) end
            return table.concat({ first, select(2, prev:gsub("\\n", "")), t2._run().id, #t2._run().events, table.concat(kinds, ",") }, "|")''')
        first, prev_lines, run_id, reloaded, kinds = out.split("|")
        self.assertEqual(first, "5")                    # start, badge, evolve, level, boss
        self.assertEqual(prev_lines, "6")               # header + 5 events
        self.assertEqual(run_id, "abc-222")
        self.assertEqual(reloaded, "1")
        self.assertEqual(kinds, "start")
        with open(os.path.join(self.tmp.name, "extensions", "TPTimeline_previous.txt"), encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[0], "run\tabc-111")
        self.assertEqual(lines[-1], "200\t16\tboss\tBeat LEADER ROXANNE")


COVERAGE_MOVES = '''
    local function mv(id, name, ty, power, cat) MoveData.Moves[id] = { id = tostring(id), name = name, type = ty, power = power, category = cat } end
    mv(53, "Flamethrower", "fire", "95", "Special")
    mv(85, "Thunderbolt", "electric", "95", "Special")
    mv(33, "Tackle", "normal", "35", "Physical")
    mv(34, "Body Slam", "normal", "85", "Physical")
    mv(45, "Growl", "normal", "0", "Status")
    mv(69, "Seismic Toss", "fighting", "0", "Physical")
    mv(237, "Hidden Power", "normal", "0", "Physical")
    PokemonData.Pokemon[25] = { name = "Pikachu", types = { "electric", "electric" } }
'''


class TestCoverage(LuaCase):
    def test_chart_matches_tracker(self):
        # our fallback chart must equal the Tracker's own Gen 3 chart, entry for entry
        path = os.path.join(TRACKER, "data", "MoveData.lua")
        if not os.path.exists(path):
            self.skipTest("Ironmon Tracker not installed")
        with open(path, encoding="utf-8") as f:
            src = f.read()
        block = re.search(r"MoveData\.TypeToEffectiveness = \{(.*?)\n\}", src, re.S).group(1)
        theirs = {}
        for atk, body in re.findall(r"(\w+) = \{([^}]*)\}", block):
            theirs[atk] = {d: float(v) for d, v in re.findall(r"(\w+) = ([\d.]+)", body)}
        out = self.lua('''
            local c = loadExtension(EXT .. "/TPCoverage.lua")
            local t = {}
            for atk, row in pairs(c.CHART) do for def, m in pairs(row) do table.insert(t, atk .. ">" .. def .. "=" .. m) end end
            return table.concat(t, ",")''')
        ours = {}
        for item in out.split(","):
            k, m = item.split("=")
            atk, d = k.split(">")
            ours.setdefault(atk, {})[d] = float(m)
        theirs = {a: r for a, r in theirs.items() if a in ours or r}
        for a in ours:
            self.assertEqual(ours[a], theirs.get(a, {}), a)
        for a, r in theirs.items():
            if a not in ("fairy", "unknown") and r:
                self.assertIn(a, ours)

    def test_coverage_groups_and_best_move(self):
        out = self.lua(COVERAGE_MOVES + '''
            local c = loadExtension(EXT .. "/TPCoverage.lua")
            PARTY[1] = { level = 30, pokemonID = 25, personality = 9, moves = { {id=85}, {id=53}, {id=33}, {id=34} } }
            local cov = c.leadCoverage()
            local s = c.summarize(cov)
            local lines = c.describe(cov)
            return table.concat({ cov.water.mult, cov.water.move, cov.ground.mult, cov.ground.move, cov.steel.move,
                cov.normal.move, cov.ghost.mult, s.super, s.neutral, s.resisted, s.immune, lines[1], lines[2] }, "|")''')
        f = out.split("|")
        self.assertEqual(f[0:2], ["2", "Thunderbolt"])          # super effective; STAB move preferred
        self.assertEqual(f[2:4], ["1", "Flamethrower"])         # Thunderbolt 0x; Flamethrower 95 beats Body Slam 85
        self.assertEqual(f[4], "Flamethrower")
        self.assertEqual(f[5], "Thunderbolt")                     # STAB 95 x 1.5 outscores Body Slam 85 at 1x
        self.assertEqual(f[6], "1")                               # Normal can't touch Ghost, but the others can
        self.assertEqual(f[7:11], ["6", "11", "0", "0"])          # Electric + Fire + Normal: nothing resists all three
        self.assertEqual(f[11], "Coverage: 2x 6, 1x 11, 0.5x 0")
        self.assertEqual(f[12], "Hits every type at least 1x")

    def test_ignores_status_fixed_damage_and_unmarked_hidden_power(self):
        out = self.lua(COVERAGE_MOVES + '''
            local c = loadExtension(EXT .. "/TPCoverage.lua")
            PARTY[1] = { level = 30, pokemonID = 25, personality = 9, moves = { {id=45}, {id=69}, {id=237} } }
            local a = c.getLines()
            HIDDEN_POWERS[9] = "ice"
            local moves = c.leadMoves(PARTY[1])
            local b = c.getLines()
            return table.concat({ a[1], a[2], #moves, moves[1].type, b[1] }, "|")''')
        self.assertEqual(out.split("|"), ["Coverage:", "no damaging moves yet", "1", "ice", "Coverage: 2x 4, 1x 9, 0.5x 4"])

    def test_lines_fit_and_table_pages(self):
        out = self.lua(COVERAGE_MOVES + '''
            local c = loadExtension(EXT .. "/TPCoverage.lua")
            local longest = 0
            local all = {}
            for t in pairs(c.CHART) do table.insert(all, t) end
            table.sort(all)
            -- every single move type and every pair, as the lead's only damaging moves
            for i, a in ipairs(all) do for j = i, #all do
                local cov = c.coverage({ { name = "A", type = a, power = 50 }, { name = "B", type = all[j], power = 50 } }, {})
                for _, l in ipairs(c.describe(cov)) do if #l > longest then longest = #l end end
            end end
            local cov = c.coverage({ { name = "Thunderbolt", type = "electric", power = 95 } }, { electric = true })
            local p1, p2 = c.rowsForPage(cov, 1), c.rowsForPage(cov, 2)
            return table.concat({ longest, #p1, #p2, p1[1].name, p2[#p2].name, p1[5].text, p2[2].text, p2[2].move }, "|")''')
        longest, n1, n2, first, last, ground, water, water_move = out.split("|")
        self.assertLessEqual(int(longest), 34)
        self.assertEqual((n1, n2, first, last), ("9", "8", "Normal", "Dark"))
        self.assertEqual((ground, water, water_move), ("0x", "2x", "Thunderbolt"))

    def test_carousel_and_screen(self):
        out = self.lua(COVERAGE_MOVES + '''
            local c = loadExtension(EXT .. "/TPCoverage.lua")
            PARTY[1] = { level = 30, pokemonID = 25, personality = 9, moves = { {id=85} } }
            c.startup()
            local idx = #TrackerScreen.CarouselItems
            IN_BATTLE = true
            local shows = tostring(TrackerScreen.CarouselItems[idx]:canShow())
            TrackerScreen.carouselIndex = idx
            c.afterRedraw()
            local drawn = DRAWN[1].text .. " / " .. DRAWN[2].text
            c.configureOptions()
            local onScreen = tostring(Program.currentScreen == c._screen)
            DRAWN = {}
            c._screen.drawScreen()
            local texts = {}
            for _, d in ipairs(DRAWN) do table.insert(texts, d.text) end
            c.unload()
            return table.concat({ idx, shows, drawn, onScreen, tostring(Program.currentScreen == TrackerScreen),
                #TrackerScreen.CarouselItems, table.concat(texts, ";") }, "|")''')
        idx, shows, drawn, on_screen, back, n, texts = out.split("|")
        self.assertEqual((idx, shows, on_screen, back, n), ("9", "true", "true", "true", "8"))
        self.assertEqual(drawn, "Cov: 2x 2, 1x 11, 0.5x 3, 0x 1 / Can't hit: GRO  Res: GRA ELE +1")
        self.assertIn("LEAD COVERAGE", texts)
        self.assertIn("Thunderbolt", texts)


class TestEncounterOdds(LuaCase):
    def test_odds_and_new_species_estimate(self):
        out = self.lua('''
            local e = loadExtension(EXT .. "/TPEncounterOdds.lua")
            local d = { id = "x", maps = {} }
            for _, id in ipairs({ 41, 41, 41, 41, 74, 74, 95 }) do e.record(d, 17, "Walking", id) end
            local o = e.odds(d.maps[17]["Walking"], e.SLOTS["Walking"])
            local parts = { o.total, o.newPct, o.unseenMax }
            for _, r in ipairs(o.rows) do table.insert(parts, r.id .. ":" .. r.n .. ":" .. r.pct) end
            local empty = e.odds({}, 5)
            table.insert(parts, tostring(empty.newPct) .. "/" .. empty.unseenMax)
            return table.concat(parts, ",")''')
        self.assertEqual(out, "7,14,9,41:4:57,74:2:29,95:1:14,nil/5")

    def test_box_lines_fit_and_areas_order(self):
        out = self.lua('''
            local e = loadExtension(EXT .. "/TPEncounterOdds.lua")
            local names = { [1] = "Fletchinder", [2] = "Crabominable", [3] = "Corviknight", [4] = "Zubat", [5] = "Geodude" }
            local d = { id = "x", maps = {} }
            for i = 1, 5 do for _ = 1, 6 - i do e.record(d, 3, "Walking", i) end end
            e.record(d, 3, "Old Rod", 4)
            local lines = e.boxLines(d, 3, "Route 102", function(id) return names[id] end, 34)
            local areas = e.areas(d, 3)
            return lines[1] .. "|" .. lines[2] .. "|" .. areas[1].area .. "," .. areas[2].area .. "|" .. tostring(e.boxLines(d, 9, "X", tostring))''')
        l1, l2, order, none = out.split("|")
        self.assertEqual(l1, "Route 102 Walking: 15 met")
        self.assertLessEqual(len(l2), 34)
        self.assertTrue(l2.startswith("Fletchinder 33%"), l2)
        self.assertRegex(l2, r"\+\d$")
        self.assertEqual(order, "Walking,Old Rod")
        self.assertEqual(none, "nil")

    def test_serialize_round_trip(self):
        out = self.lua('''
            local e = loadExtension(EXT .. "/TPEncounterOdds.lua")
            local d = { id = "abc-7", maps = {} }
            e.record(d, 17, "Walking", 41) e.record(d, 17, "Walking", 41) e.record(d, 17, "Super Rod", 130)
            e.record(d, 2, "Surfing", 72)
            local text = e.serialize(d)
            return text .. "#" .. e.serialize(e.parse(text))''')
        a, b = out.split("#")
        self.assertEqual(a, b)
        self.assertIn("17\tSuper Rod\t130\t1", a)
        self.assertTrue(a.startswith("run\tabc-7\n2\tSurfing"))

    def test_counts_each_wild_pokemon_once(self):
        out = self.lua('''
            PokemonData.Pokemon[41] = { name = "Zubat" }
            PokemonData.Pokemon[74] = { name = "Geodude" }
            Tracker.Data.trainerID = 5
            MAP_ID = 17
            local e = loadExtension(EXT .. "/TPEncounterOdds.lua")
            e.startup()
            local seen = {}
            local function battle(personality, id, area, wild, placed)
                IN_BATTLE = true
                Battle.isWildEncounter = wild
                Battle.CurrentRoute = { encounterArea = area, hasInfo = true }
                Battle.BattleParties = { [1] = { [1] = { seenAlready = placed } } }
                ENEMY[1] = { personality = personality, pokemonID = id, level = 5 }
                e.afterProgramDataUpdate()
                e.afterProgramDataUpdate()
            end
            battle(1001, 41, "Walking", true, false)          -- the Tracker hasn't placed it yet: wait
            table.insert(seen, e.getLines() == nil and "none" or "some")
            battle(1001, 41, "Walking", true, true)
            battle(1002, 41, "Walking", true, true)
            battle(1003, 74, "Walking", true, true)
            battle(1003, 74, "Walking", true, true)           -- same Pokemon again (a reloaded state)
            battle(2000, 74, "Trainer", false, true)          -- trainer battle: not counted
            battle(1004, 74, "Static", true, true)            -- a static encounter: not counted
            battle(1005, 74, "Good Rod", true, true)
            IN_BATTLE = false
            local lines = e.getLines()
            table.insert(seen, lines[1])
            table.insert(seen, lines[2])
            local f = io.open(FileManager.prependDir("extensions/TPEncounterOdds.txt"))
            local text = f:read("*a") f:close()
            local again = loadExtension(EXT .. "/TPEncounterOdds.lua")
            again.startup()
            table.insert(seen, (again.getLines() or {})[1] or "lost")
            Tracker.Data.trainerID = 6                       -- a new seed starts fresh
            again.afterProgramDataUpdate()
            table.insert(seen, tostring(again.getLines()))
            TrackerScreen.carouselIndex = #TrackerScreen.CarouselItems
            e.afterRedraw()
            e.configureOptions()
            Program.currentScreen.drawScreen()
            e.unload()
            table.insert(seen, tostring(Program.currentScreen == TrackerScreen))
            return table.concat(seen, "|")''')
        parts = out.split("|")
        self.assertEqual(parts[0], "none")
        self.assertEqual(parts[1], "Map 17 Walking: 3 met")
        self.assertEqual(parts[2], "Zubat 67% Geodude 33%")
        self.assertEqual(parts[3], "Map 17 Walking: 3 met")         # saved and read back
        self.assertEqual(parts[4], "nil")
        self.assertEqual(parts[5], "true")


class TestCatalog(unittest.TestCase):
    def test_entries_match_files_and_export(self):
        import export_for_mods
        with open(os.path.join(ROOT, "catalog_entries.json"), encoding="utf-8") as f:
            entries = json.load(f)["mods"]
        keys = sorted(e["extension"]["key"] for e in entries)
        self.assertEqual(keys, sorted(n[:-4] for n in os.listdir(EXT) if n.endswith(".lua")))
        self.assertEqual(len({e["id"] for e in entries}), len(entries))
        for e in entries:
            with open(os.path.join(EXT, e["extension"]["key"] + ".lua"), encoding="utf-8") as f:
                lua_version = re.search(r'self\.version\s*=\s*"([^"]+)"', f.read()).group(1)
            self.assertEqual(e["version"], lua_version, e["id"])     # the mods catalog checks the same
            self.assertEqual(e["kind"], "tracker_extension")
            self.assertIn(e["ironmon"]["category"], ("info", "display"))
            self.assertEqual(e["license"], "MIT")
        with tempfile.TemporaryDirectory() as d:
            written = export_for_mods.export(d)
            self.assertEqual(len(written), len(entries))
            for e in entries:
                base = os.path.join(d, os.path.basename(e["bundle_dir"]))
                self.assertTrue(os.path.exists(os.path.join(base, "LICENSE")))
                self.assertTrue(os.path.exists(os.path.join(base, "files", e["extension"]["key"] + ".lua")))
            open(os.path.join(written[0], "other.txt"), "w", encoding="utf-8").close()
            with self.assertRaises(SystemExit):
                export_for_mods.export(d)


class TestLeadDetails(LuaCase):
    def test_nature_and_ability_lines(self):
        out = self.lua('''
            local d = loadExtension(EXT .. "/TPLeadDetails.lua")
            return table.concat({ d.natureLine(3), d.natureLine(0), d.natureLine(24), d.natureLine(10), d.natureLine(16),
                d.natureLine(3, { "H", "L", "B", "Hardi" }), tostring(d.natureLine(25)), tostring(d.natureLine(nil)),
                d.abilityLine(22, "Intimidate"), d.abilityLine(200, "Made Up"), tostring(d.abilityLine(22, nil)) }, "|")''')
        self.assertEqual(out.split("|"), ["Adamant: +Atk -SpA", "Hardy: neutral", "Quirky: neutral", "Timid: +Spe -Atk",
                                          "Mild: +SpA -Def", "Hardi: +Atk -SpA", "nil", "nil",
                                          "Intimidate: foe Atk -1 on entry", "Made Up", "nil"])

    def test_every_ability_line_fits(self):
        if not os.path.isdir(TRACKER):
            self.skipTest("Ironmon Tracker not installed")
        with open(os.path.join(TRACKER, "data", "AbilityData.lua"), encoding="utf-8") as f:
            names = {int(i): n for i, n in re.findall(r'id = (\d+),\s*name = "([^"]+)"', f.read()) if int(i) > 0}
        self.assertEqual(len(names), 76)
        table = "{" + ",".join(f'[{i}]="{n}"' for i, n in names.items()) + "}"
        out = self.lua(f'''
            local d = loadExtension(EXT .. "/TPLeadDetails.lua")
            local bad, count = {{}}, 0
            for id, name in pairs({table}) do
                count = count + 1
                local line = d.abilityLine(id, name)
                if not d.ABILITY_SHORT[id] or #line > 34 or not line:find(":") then table.insert(bad, line) end
            end
            for n = 0, 24 do if #d.natureLine(n) > 34 then table.insert(bad, d.natureLine(n)) end end
            return count .. "|" .. table.concat(bad, ";")''')
        self.assertEqual(out, "76|")

    def test_pages_and_flipping(self):
        out = self.lua('''
            local d = loadExtension(EXT .. "/TPLeadDetails.lua")
            PokemonData.Pokemon[4] = { name = "Charmander", evolution = "16", movelvls = { { 7, 13, 19 } }, abilities = { 66, 66 } }
            AbilityData.Abilities[66] = { id = 66, name = "Blaze" }
            PARTY[1] = { pokemonID = 4, level = 14, currentExp = 120, totalExp = 400, nature = 15, abilityNum = 0 }
            local out = {}
            for _, t in ipairs({ 0, 3, 4, 8 }) do
                d.now = function() return t end
                local l = d.getLines(); table.insert(out, l[1] .. " / " .. l[2])
            end
            PARTY[1] = nil
            local l = d.getLines(); table.insert(out, l[1] .. " / " .. l[2])
            return table.concat(out, "|")''')
        self.assertEqual(out.split("|"), [
            "Modest: +SpA -Atk / Blaze: Fire x1.5 at low HP", "Modest: +SpA -Atk / Blaze: Fire x1.5 at low HP",
            "Lv 14: 280 exp to Lv 15 (30%) / Evolves Lv 16, move Lv 19", "Modest: +SpA -Atk / Blaze: Fire x1.5 at low HP",
            "Lead Details: / no Pokemon in your party yet"])

    def test_no_duplicate_page_with_level_planner(self):
        out = self.lua('''
            local d = loadExtension(EXT .. "/TPLeadDetails.lua")
            PokemonData.Pokemon[4] = { name = "Charmander", evolution = "16", movelvls = { { 7, 13, 19 } }, abilities = { 66, 66 } }
            AbilityData.Abilities[66] = { id = 66, name = "Blaze" }
            PARTY[1] = { pokemonID = 4, level = 14, currentExp = 120, totalExp = 400, nature = 15, abilityNum = 0 }
            local before = tostring(d.plannerOn()) .. #d.pages(d.leadInfo(), d.plannerOn())
            CustomCode = { ExtensionLibrary = { TPLevelPlanner = { isEnabled = true } } }
            local on = tostring(d.plannerOn()) .. #d.pages(d.leadInfo(), d.plannerOn())
            d.now = function() return 4 end
            local l = d.getLines()
            CustomCode.ExtensionLibrary.TPLevelPlanner.isEnabled = false
            local off = tostring(d.plannerOn())
            local onlyProgress = #d.pages({ level = 5, currentExp = 1, totalExp = 2 }, true)
            CustomCode = nil
            return table.concat({ before, on, l[1], off, onlyProgress }, "|")''')
        self.assertEqual(out.split("|"), ["false2", "true1", "Modest: +SpA -Atk", "false", "1"])

    def test_turns_on_built_ins_once(self):
        out = self.lua('''
            local d = loadExtension(EXT .. "/TPLeadDetails.lua")
            Options["Show experience points bar"] = false
            Options["Color stat numbers by nature"] = false
            local first = d.enableBuiltIns()
            local after = tostring(Options["Show experience points bar"]) .. tostring(Options["Color stat numbers by nature"])
            EXT_SETTINGS.builtInsOn = SAVED.builtInsOn          -- as the Tracker would read it back
            Options["Show experience points bar"] = false       -- the player turns it off again
            local second = d.enableBuiltIns()
            return table.concat({ tostring(first), after, tostring(second), tostring(Options["Show experience points bar"]),
                SETTINGS_SAVED }, "|")''')
        self.assertEqual(out, "true|truetrue|false|false|1")

    def test_carousel_in_and_out_of_battle(self):
        out = self.lua('''
            local d = loadExtension(EXT .. "/TPLeadDetails.lua")
            d.startup()
            local idx = #TrackerScreen.CarouselItems
            local item = TrackerScreen.CarouselItems[idx]
            local a = tostring(item:canShow()); IN_BATTLE = true; local b = tostring(item:canShow())
            Battle.isViewingOwn = false; local c = tostring(item:canShow()); Battle.isViewingOwn = true
            TrackerScreen.carouselIndex = idx
            d.afterRedraw()
            local drawn = #DRAWN
            d.unload()
            return table.concat({ a, b, c, drawn, tostring(TrackerScreen.CarouselItems[idx]) }, "|")''')
        self.assertEqual(out, "true|true|false|2|nil")


class TestTrackerCompatibility(unittest.TestCase):
    """Every Tracker global the extensions call must exist in the installed Ironmon Tracker."""
    GLOBALS = ["TrackerAPI", "Tracker", "Program", "Battle", "TrackerScreen", "Drawing", "Utils", "Theme", "Constants",
               "PokemonData", "GameSettings", "Options", "Main", "Input", "FileManager", "TrainerData", "MoveData",
               "AbilityData", "RouteData"]

    def test_api_exists(self):
        if not os.path.isdir(TRACKER):
            self.skipTest("Ironmon Tracker not installed")
        src = ""
        for dp, _, fs in os.walk(TRACKER):
            for f in fs:
                if f.endswith(".lua"):
                    with open(os.path.join(dp, f), encoding="utf-8", errors="replace") as fh:
                        src += fh.read() + "\n"
        missing = []
        for name in os.listdir(EXT):
            with open(os.path.join(EXT, name), encoding="utf-8") as fh:
                code = fh.read()
            for g, attr in sorted(set(re.findall(r"\b(" + "|".join(self.GLOBALS) + r")\.(\w+)", code))):
                defined = re.search(rf"\b{g}\.{attr}\s*=|function\s+{g}[.:]{attr}\b", src)
                in_table = re.search(rf"(?ms)^{g}\s*=\s*\{{.*?^\s*{attr}\s*=", src)
                if not (defined or in_table):
                    missing.append(f"{name}: {g}.{attr}")
        self.assertEqual(missing, [])


class TestLiveCheckTool(unittest.TestCase):
    """tools/live_check.py: the private copy must never point back at the real install."""

    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import live_check
        self.lc = live_check

    def test_settings_are_isolated(self):
        real = "\n".join([
            "[config]", r"Randomizer_JAR=C:\x\ZX.jar", r"Source_ROM=C:\x\LG.gba", r"Settings_File=C:\x\a.rnqs", "",
            "[tracker]", "Generate_ROM_each_time=true", "Use_premade_ROMs=false", "Active_Profile=launcher-leafgreen-custom", "",
            "[network]", "AutoConnectStartup=true", "",
            "[extensions]", "LauncherBridge=true", "TPCoverage=true", "LeadFollower=false", "",
            "[theme]", "Default_text=EEF5F8", "",
            "[extconfig]", r"LauncherBridge_EventsFile=C:\x\tracker.jsonl", "Other_Key=1", ""])
        out = self.lc.isolate_settings(real)
        for gone in ("ZX.jar", "LG.gba", "a.rnqs", "launcher-leafgreen-custom", "tracker.jsonl", "LauncherBridge=true",
                     "Generate_ROM_each_time=true", "AutoConnectStartup=true"):
            self.assertNotIn(gone, out)
        for kept in ("LeadFollower=false", "LauncherBridge=false", "TPLeadDetails=true", "TPTimeline=true",
                     "TPCoverage=true", "Default_text=EEF5F8", "Other_Key=1", "\n\n[theme]"):
            self.assertIn(kept, out)
        self.assertEqual(out.count("TPCoverage="), 1)
        bare = self.lc.isolate_settings("[tracker]\nX=1\n")
        self.assertIn("[extensions]\nLauncherBridge=false\nTPBossCheck=true", bare)

    def test_changes_ignore_the_launcher_browser_profile(self):
        window = os.path.join(self.lc.IRONMON, "Launcher", "data", "window", "Default", "LOG")
        notes = os.path.join(self.lc.IRONMON, "Ironmon-Tracker", "tracker_notes", "x.tdat")
        before = {window: (1, 1), notes: (1, 1)}
        after = {window: (2, 1), notes: (2, 1)}
        self.assertEqual(self.lc.changed(before, after), [notes])
        self.assertEqual(self.lc.changed(before, dict(before)), [])

    def test_refuses_a_copy_inside_the_real_install(self):
        with self.assertRaises(SystemExit):
            orig = self.lc.busy
            self.lc.busy = lambda: None
            try:
                self.lc.main(["--rom", "x.gba", "--save", "x.SaveRAM", "--copy", os.path.join(self.lc.IRONMON, "copy")])
            finally:
                self.lc.busy = orig


if __name__ == "__main__":
    unittest.main()
