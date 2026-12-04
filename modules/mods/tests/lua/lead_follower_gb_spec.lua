-- Tests for LeadFollowerGB.lua with fake Gen 1/2 WRAM and a mocked BizHawk API.
-- Usage (from lua_runner.py): spec(scriptPath, testName, fakeTrackerDir) -> "ok" or raises an error.
local SCRIPT, TEST, TRACKER = ...

local function fail(msg, ...) error(string.format(msg, ...), 2) end
local function eq(a, b, what) if a ~= b then fail("%s: expected %s, got %s", what or "value", tostring(b), tostring(a)) end end

--------------------------------------------------------------------------------------------------
-- Mocked BizHawk
--------------------------------------------------------------------------------------------------
local wram, writes = {}, 0
local callbacks, exits = {}, {}
local draws, clears = {}, 0
local function noWrite() writes = writes + 1; error("memory write attempted") end
memory = {
	getmemorydomainlist = function() return { "ROM", "WRAM", "VRAM", "OAM", "HRAM", "System Bus" } end,
	getmemorydomainsize = function() return 0x8000 end,
	read_u8 = function(addr, domain)
		assert(domain == "WRAM", "expected WRAM reads, got " .. tostring(domain))
		return wram[addr] or 0
	end,
	write_u8 = noWrite, writebyte = noWrite, write_u16_le = noWrite, write_bytes_as_array = noWrite,
}
event = {
	onframeend = function(fn, name) callbacks[#callbacks + 1] = fn end,
	onexit = function(fn) exits[#exits + 1] = fn end,
}
gui = {
	clearGraphics = function() clears = clears + 1; draws = {} end,
	drawImageRegion = function(path, sx, sy, sw, sh, x, y, w, h)
		draws[#draws + 1] = { path = path, sx = sx, sy = sy, sw = sw, sh = sh, x = x, y = y, w = w, h = h }
	end,
}
local logged = {}
console = { log = function(s) logged[#logged + 1] = s end }

local mod
local function load(game, trackerDir)
	callbacks, exits, draws, clears = {}, {}, {}, 0
	IRONMODS_CONFIG = { game = game, tracker_dir = trackerDir or TRACKER }
	mod = dofile(SCRIPT)
	return mod
end

-- WRAM offset for a C000-DFFF address in bank 0/1
local function w(addr, v) wram[addr - 0xC000] = v & 0xFF end
local function r(addr) return wram[addr - 0xC000] or 0 end
local function frame() for _, fn in ipairs(callbacks) do fn() end end
local function frames(n) for _ = 1, n do frame() end end
-- the whole follower frame (it's drawn in pieces around the player); nil when nothing is drawn
local function last()
	if #draws == 0 or not mod.lastLayout then return nil end
	local l = mod.lastLayout
	return { path = draws[1].path, sx = l.sx, sy = l.sy, sw = l.sw, sh = l.sh, x = l.x, y = l.y, w = l.w, h = l.h }
end
local function overPlayer()
	for _, d in ipairs(draws) do
		if d.x < 79 and d.x + d.w > 65 and d.y < 80 and d.y + d.h > 64 then return true end
	end
	return false
end
-- the follower's foot point, from the last draw
local function anchorX() local d = last(); return d and (d.x + d.w / 2) end

--------------------------------------------------------------------------------------------------
-- Fake Gen 1 (Red/Blue)
--------------------------------------------------------------------------------------------------
local R = { tilemap = 0xC3A0, party = 0xD164, battle = 0xD057, counter = 0xCFC5, x = 0xD362, y = 0xD361,
	stepY = 0xC103, stepX = 0xC105, image = 0xC102, map = 0xD35E, surf = 0xD700 }

local function gen1(species)
	for k in pairs(wram) do wram[k] = nil end
	w(R.x, 10); w(R.y, 10); w(R.map, 1); w(R.party, species or 176) -- 176 = Charmander (#4)
	w(R.image, 0)
	for i = 0, 359 do w(R.tilemap + i, 0x10) end -- map tiles
end

-- pokered: counter 8, then 7..0 one per frame (two per frame on the bike); coords change at 0
local function step1(dx, dy, perFrame)
	perFrame = perFrame or 1
	w(R.stepX, dx); w(R.stepY, dy)
	local c = 8
	while c > 0 do
		c = math.max(0, c - perFrame)
		w(R.counter, c)
		if c == 0 then w(R.x, r(R.x) + dx); w(R.y, r(R.y) + dy) end
		frame()
	end
	w(R.stepX, 0); w(R.stepY, 0)
	frame()
end

--------------------------------------------------------------------------------------------------
-- Fake Gen 2 (Crystal / Gold)
--------------------------------------------------------------------------------------------------
local C = { tilemap = 0xC4A0, party = 0xDCD8, obj = 0xD4D6, state = 0xD95D, battle = 0xD22D, group = 0xDCB5, num = 0xDCB6 }
local G = { tilemap = 0xC3A0, party = 0xDA23, obj = 0xD1FD, state = 0xD682, battle = 0xD116, group = 0xDA00, num = 0xDA01 }

local function gen2(A, species)
	for k in pairs(wram) do wram[k] = nil end
	w(A.group, 3); w(A.num, 4); w(A.party, species or 155) -- Cyndaquil
	w(A.obj + 0x10, 20); w(A.obj + 0x11, 20); w(A.obj + 0x12, 20); w(A.obj + 0x13, 20)
	for i = 0, 359 do w(A.tilemap + i, 0x05) end
end

-- pokecrystal: MAP = LAST + step and STEP_DURATION = 16 at the start, -1 per frame, LAST = MAP at 0
local function step2(A, dx, dy, duration)
	duration = duration or 16
	w(A.obj + 0x10, r(A.obj + 0x12) + dx); w(A.obj + 0x11, r(A.obj + 0x13) + dy)
	for d = duration, 1, -1 do
		w(A.obj + 0x0A, d - 1)
		if d == 1 then w(A.obj + 0x12, r(A.obj + 0x10)); w(A.obj + 0x13, r(A.obj + 0x11)) end
		frame()
	end
	frame()
end

--------------------------------------------------------------------------------------------------
-- Tests
--------------------------------------------------------------------------------------------------
local T = {}

function T.gen1_follows()
	gen1(); load("red"); frames(3)
	eq(last(), nil, "nothing before the first step")
	step1(1, 0)
	eq(anchorX(), 56, "one tile west of the player (center 72)")
	if not last().path:find("spritesWalkingPals/idle/4.png", 1, true) then fail("path %s", last().path) end
	eq(last().sy, last().sh * 2, "row 3 (facing right)")
	-- second step: a tile behind all the way, walking
	w(R.stepX, 1); w(R.stepY, 0)
	for c = 7, 4, -1 do w(R.counter, c); frame() end
	eq(anchorX(), 56, "a tile behind mid-step")
	if not last().path:find("walk/4.png", 1, true) then fail("walk sheet mid-step, got %s", last().path) end
	eq(last().w, last().sw * 0.5, "drawn at half size")
end

function T.gen1_bike_and_turn()
	gen1(); load("blue"); frames(2)
	step1(0, 1, 2) -- bike: two counts per frame
	step1(0, 1, 2)
	local d = last()
	eq(anchorX(), 72, "same column")
	eq(d.sy, 0, "facing down")
	step1(1, 0)
	eq(anchorX(), 56, "behind after turning east")
end

function T.gen1_hides()
	gen1(); load("red"); frames(2)
	step1(1, 0)
	if not last() then fail("expected a follower") end
	w(R.battle, 1); frame()
	eq(last(), nil, "hidden in battle")
	w(R.battle, 0); frame()
	if not last() then fail("back after battle") end
	w(R.surf, 2); frame(); eq(last(), nil, "hidden while surfing"); w(R.surf, 0)
	w(R.image, 0xFF); frame(); eq(last(), nil, "hidden when the player sprite is"); w(R.image, 0)
	-- a text box over the follower's tile (block at 48,64 = tiles 6-7, rows 8-9)
	w(R.tilemap + 8 * 20 + 6, 0x79); frame()
	eq(last(), nil, "hidden under a text box")
	w(R.tilemap + 8 * 20 + 6, 0x10); frame()
	if not last() then fail("back after the text box") end
	-- a text box elsewhere doesn't matter
	for col = 0, 19 do w(R.tilemap + 14 * 20 + col, 0x7F) end; frame()
	if not last() then fail("a text box at the bottom doesn't hide it") end
end

function T.gen1_warp()
	gen1(); load("red"); frames(2)
	step1(1, 0)
	w(R.map, 2); w(R.x, 3); frame()
	eq(last(), nil, "hidden after a warp")
	step1(-1, 0)
	eq(anchorX(), 88, "east of the player after the first step")
end

function T.gen2_crystal_follows()
	gen2(C); load("crystal"); frames(2)
	step2(C, 0, -1)
	local d = last()
	if not d then fail("expected a follower") end
	eq(anchorX(), 72, "same column")
	if not d.path:find("idle/155.png", 1, true) then fail("path %s", d.path) end
	eq(d.sy, d.sh * 4, "row 5 (facing up)")
	-- next step: mid-way stays a tile behind
	w(C.obj + 0x11, r(C.obj + 0x13) - 1)
	for dur = 15, 8, -1 do w(C.obj + 0x0A, dur); frame() end
	local cy = last().y
	step2(C, 0, 0) -- (finish: duration hits 0 inside)
	if not cy then fail("drawn mid-step") end
end

function T.gen2_gold_and_hides()
	gen2(G, 158); load("gold"); frames(2)
	step2(G, -1, 0)
	eq(anchorX(), 88, "east of the player")
	w(G.battle, 1); frame(); eq(last(), nil, "hidden in battle"); w(G.battle, 0); frames(2)
	w(G.state, 4); frame(); eq(last(), nil, "hidden while surfing"); w(G.state, 0); frames(2)
	w(G.obj + 0x04, 0x01); frame(); eq(last(), nil, "hidden when the player is invisible"); w(G.obj + 0x04, 0)
	w(G.party, 0xFD); frame(); eq(last(), nil, "no egg follower")
	w(G.group, 9); w(G.party, 158); frame(); eq(last(), nil, "map change hides")
end

function T.icon_fallback()
	gen1(); load("red", TRACKER .. "missing/"); frames(2)
	step1(1, 0)
	if not last() or not last().path:find("images/pokemon/4.gif", 1, true) then fail("icon path %s", last() and last().path) end
	eq(anchorX(), 56, "icon placement")
end

function T.yellow_not_supported()
	gen1(); load("yellow")
	eq(#callbacks, 0, "no frame callback for Yellow (it has its own Pikachu follower)")
	if not (logged[#logged] or ""):find("not supported") then fail("expected a console note") end
end

function T.never_writes_and_clears()
	gen1(); load("red"); frames(2)
	step1(1, 0); step1(0, 1); step1(-1, 0); frames(30)
	local before = clears
	w(R.battle, 1); frames(5)
	if clears ~= before + 1 then fail("expected exactly one clear when hiding, got %d", clears - before) end
	for _, fn in ipairs(exits) do fn() end
	eq(writes, 0, "memory writes")
end

function T.gen1_dex_table()
	local m = load("red")
	eq(m.GEN1_DEX[153], 1, "Bulbasaur"); eq(m.GEN1_DEX[84], 25, "Pikachu"); eq(m.GEN1_DEX[21], 151, "Mew")
	local n = 0
	for _ in pairs(m.GEN1_DEX) do n = n + 1 end
	eq(n, 151, "all 151")
end

function T.player_stays_in_front()
	gen2(C); load("crystal"); frames(2)
	step2(C, 0, 1) -- walking down: the follower is north, standing over the player's head
	if not last() then fail("expected a follower") end
	if overPlayer() then fail("a piece covers the player (follower north)") end
	if #draws < 2 then fail("expected the frame split around the player, got %d", #draws) end
	for _, d in ipairs(draws) do
		eq(d.sw, d.w * 2, "pieces keep the half scale (w)"); eq(d.sh, d.h * 2, "pieces keep the half scale (h)")
		eq(d.sx - last().sx, (d.x - last().x) * 2, "piece source x")
	end
	step2(C, -1, 0); step2(C, -1, 0) -- walking west: beside the player
	if overPlayer() then fail("a piece covers the player (follower east)") end
	step2(C, 0, -1); step2(C, 0, -1) -- walking up: the follower is south, in front
	eq(#draws, 1, "whole when south of the player")
end

function T.list()
	local names = {}
	for k in pairs(T) do if k ~= "list" then names[#names + 1] = k end end
	table.sort(names)
	return table.concat(names, ",")
end

local fn = T[TEST]
if not fn then error("unknown test " .. tostring(TEST)) end
return fn() or "ok"
