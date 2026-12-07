-- Tests for LeadFollower.lua with a fake Gen 3 overworld in memory and mocked Tracker / BizHawk APIs.
-- Usage (from lua_runner.py): spec(extensionPath, testName) -> "ok" or raises an error.
local EXT_PATH, TEST = ...

local function fail(msg, ...) error(string.format(msg, ...), 2) end
local function eq(a, b, what) if a ~= b then fail("%s: expected %s, got %s", what or "value", tostring(b), tostring(a)) end end

--------------------------------------------------------------------------------------------------
-- Fake game memory
--------------------------------------------------------------------------------------------------
local ADDR = {
	emerald = { objectEvents = 0x02037350, playerAvatar = 0x02037590, sprites = 0x02020630, gMain = 0x030022C0,
		cameraX = 0x03005DEC, cameraY = 0x03005DE8, spriteOffX = 0x02021BBC, spriteOffY = 0x02021BBE, overworld = 0x08085E5D, game = 2 },
	frlg10 = { objectEvents = 0x02036E38, playerAvatar = 0x02037078, sprites = 0x0202063C, gMain = 0x030030F0,
		cameraX = 0x0300506C, cameraY = 0x03005068, spriteOffX = 0x02021BC8, spriteOffY = 0x02021BCA, overworld = 0x080565B5, game = 3 },
	frlg11 = { objectEvents = 0x02036E38, playerAvatar = 0x02037078, sprites = 0x0202063C, gMain = 0x030030F0,
		cameraX = 0x0300506C, cameraY = 0x03005068, spriteOffX = 0x02021BC8, spriteOffY = 0x02021BCA, overworld = 0x080565C9, game = 3 },
}
-- Ruby/Sapphire (pret pokeruby .sym): same RAM in every English revision; CB2_Overworld and the start menu tasks move
local RS_RAM = { objectEvents = 0x030048A0, playerAvatar = 0x0202E858, sprites = 0x02020004, gMain = 0x03001770,
	cameraX = 0x0300489C, cameraY = 0x03004898, spriteOffX = 0x030024D0, spriteOffY = 0x030027E0, game = 1, tasks = 0x03004B20 }
for name, code in pairs({ ruby10 = { 0x080543A5, 0x08071255, 0x080712B5 }, ruby11 = { 0x080543C5, 0x08071275, 0x080712D5 },
		sapphire10 = { 0x080543A9, 0x08071259, 0x080712B9 }, sapphire11 = { 0x080543C9, 0x08071279, 0x080712D9 } }) do
	local g = {}
	for k, v in pairs(RS_RAM) do g[k] = v end
	g.overworld, g.taskStartMenu, g.taskStartMenuInput = code[1], code[2], code[3]
	ADDR[name] = g
end

local mem, writes, reads = {}, 0, 0
local function w8(a, v) mem[a] = v & 0xFF end
local function w16(a, v) w8(a, v); w8(a + 1, v >> 8) end
local function w32(a, v) w16(a, v); w16(a + 2, v >> 16) end
local function r8(a) reads = reads + 1; return mem[a] or 0 end

local G -- current game addresses
local player = { x = 10, y = 10, spriteId = 3 }
local cam = { x = 0, y = 0 }

local function syncPlayer()
	local obj = G.objectEvents -- object event 0 is the player
	w16(obj + 0x10, player.x); w16(obj + 0x12, player.y)
	w16(obj + 0x14, player.px or player.x); w16(obj + 0x16, player.py or player.y)
	w8(obj + 0x18, (player.facing or 1) | ((player.facing or 1) << 4))
	w8(obj + 0x09, player.mapNum or 5); w8(obj + 0x0A, player.mapGroup or 0)
	w16(G.cameraX, cam.x); w16(G.cameraY, cam.y)
end

local function setupGame(name)
	G = ADDR[name]
	for k in pairs(mem) do mem[k] = nil end
	player = { x = 10, y = 10, spriteId = 3, facing = 1 }
	cam = { x = 0, y = 0 }
	w32(G.gMain + 4, G.overworld)
	w8(G.playerAvatar + 0, 0x01) -- on foot
	w8(G.playerAvatar + 3, 0)
	w8(G.playerAvatar + 4, player.spriteId)
	w8(G.playerAvatar + 5, 0)
	w32(G.objectEvents, 0x10001) -- active + isPlayer
	w8(G.objectEvents + 0x04, player.spriteId)
	local spr = G.sprites + player.spriteId * 0x44
	w16(spr + 0x20, 120); w16(spr + 0x22, 80) -- centered player sprite (16x32)
	w8(spr + 0x29, 0xF0)                       -- centerToCornerVecY = -16
	w8(spr + 0x3E, 0x01)                       -- inUse, no coord offset
	syncPlayer()
	GameSettings.game = G.game
	GameSettings.versiongroup = G.game == 3 and 2 or 1
end

--------------------------------------------------------------------------------------------------
-- Mocked Tracker / BizHawk
--------------------------------------------------------------------------------------------------
local function noWrite() writes = writes + 1; error("game memory write attempted") end
memory = setmetatable({}, { __index = function(_, k)
	if tostring(k):find("write") then return noWrite end
	return function() return 0 end
end })
Memory = {
	readbyte = function(a) return r8(a) end,
	readword = function(a) return r8(a) | (r8(a + 1) << 8) end,
	readdword = function(a) return r8(a) | (r8(a + 1) << 8) | (r8(a + 2) << 16) | (r8(a + 3) << 24) end,
	writebyte = noWrite, writeword = noWrite, writedword = noWrite,
}
GameSettings = { game = 2, versiongroup = 1, language = "English" }
Main = { IsOnBizhawk = function() return true end }
local inBattle, leadId = false, 25
Battle = { inActiveBattle = function() return inBattle end }
Tracker = { getPokemon = function() return leadId and { pokemonID = leadId, isEgg = 0 } or nil end }
PokemonData = { isValid = function(id) return id ~= nil and id >= 1 and id <= 411 end }
local redraws = 0
local menuWindow = 0
GameSettings.sStartMenuWindowId = 0x0203CD8C
Program = { Frames = { waitToDraw = 30 }, inStartMenu = false,
	isInStartMenu = function() return menuWindow == 1 end,
	isValidMapLocation = function() return true end,
	redraw = function() redraws = redraws + 1 end }
local WALKING_PALS = {
	[25] = { walk = { w = 32, h = 40, durations = { 8, 10, 8, 10 } }, idle = { w = 40, h = 56, durations = { 40, 2, 3, 3, 3, 2 } } },
}
SpriteData = { WalkingPals = WALKING_PALS }
FileManager = { slash = "/", buildImagePath = function(folder, name, ext) return "images/" .. folder .. "/" .. name .. (ext or "") end }
local draws = {}
Drawing = { drawImageRegion = function(path, sx, sy, sw, sh, dx, dy)
	draws[#draws + 1] = { path = path, sx = sx, sy = sy, w = sw, h = sh, dx = dx, dy = dy }
end }
TrackerAPI = { getExtensionSetting = function() return nil end }

local ext = dofile(EXT_PATH)()
local Core = ext.Core

-- One emulated frame: the Tracker calls afterEachFrame, then redraws if asked (Program.mainLoop order)
local lastDraw, requested = nil, 0
local function frame()
	ext.afterEachFrame()
	if Program.Frames.waitToDraw <= 0 then
		requested = requested + 1
		draws = {}
		ext.afterRedraw()
		lastDraw = ext.lastLayout -- the whole follower frame (drawn in pieces around the player); nil = cleared
		Program.Frames.waitToDraw = 30
	else
		Program.Frames.waitToDraw = Program.Frames.waitToDraw - 1
	end
end
local function frames(n) for _ = 1, n do frame() end end

-- A walking step: coords update first, then the camera scrolls 16 px over 8 frames (2 px per frame)
local function step(dx, dy, perFrame)
	perFrame = perFrame or 2
	player.px, player.py = player.x, player.y
	player.x, player.y = player.x + dx, player.y + dy
	player.facing = (dy > 0 and 1) or (dy < 0 and 2) or (dx < 0 and 3) or 4
	w8(G.playerAvatar + 3, 1)
	syncPlayer()
	frame() -- the frame the step begins: camera hasn't moved yet
	local dist = 16 * math.max(math.abs(dx), math.abs(dy))
	for _ = 1, dist // perFrame do
		cam.x, cam.y = cam.x - dx * perFrame // math.max(1, math.abs(dx)), cam.y - dy * perFrame // math.max(1, math.abs(dy))
		if dx == 0 then cam.x = cam.x + 0 end
		syncPlayer()
		frame()
	end
	w8(G.playerAvatar + 3, 0)
	syncPlayer()
	frame()
end

-- the follower's foot point (anchor) reconstructed from the last draw
local function anchor()
	if not lastDraw then return nil end
	local d = lastDraw
	local kind = d.path:match("spritesWalkingPals/(%a+)/")
	if kind then
		local feet = Core.feet(25, kind)
		return d.dx + d.w // 2, d.dy + d.h // 2 + feet + ext.Settings.groundOffset, kind, d.sy // d.h + 1
	end
	return d.dx + 16, d.dy + 30 + ext.Settings.groundOffset, "icon", 0
end

local PLAYER_X, PLAYER_BOTTOM = 120, 96

-- a game loaded and the Tracker running for a moment before the player moves
local function start(name)
	setupGame(name)
	ext.startup()
	frames(3)
end

--------------------------------------------------------------------------------------------------
-- Tests
--------------------------------------------------------------------------------------------------
local T = {}

function T.hidden_until_first_step()
	start("emerald")
	frames(40)
	eq(lastDraw, nil, "no follower before the player moves")
end

function T.follows_east()
	start("emerald")
	frames(5)
	step(1, 0)
	frames(3)
	local x, y, kind, row = anchor()
	eq(x, PLAYER_X - 16, "follower one tile west of the player")
	eq(y, PLAYER_BOTTOM, "same row as the player")
	eq(row, 3, "faces right")
	eq(kind, "idle", "idle once stopped")
	-- second step: stays exactly a tile behind the whole way and walks
	player.px = player.x
	step(1, 0)
	eq(anchor(), PLAYER_X - 16, "still a tile behind")
end

function T.walk_animation_mid_step()
	start("emerald")
	step(1, 0)
	-- start a second step and stop halfway
	player.px, player.py = player.x, player.y
	player.x = player.x + 1
	w8(G.playerAvatar + 3, 1)
	syncPlayer(); frame()
	for _ = 1, 4 do cam.x = cam.x - 2; syncPlayer(); frame() end
	local x, _, kind, row = anchor()
	eq(kind, "walk", "walk sheet while moving")
	eq(row, 3, "facing right")
	eq(x, PLAYER_X - 16, "a tile behind the drawn player mid-step")
	if not lastDraw.path:find("images/spritesWalkingPals/walk/25.png", 1, true) then fail("path %s", lastDraw.path) end
end

function T.turns_corner()
	start("emerald")
	step(1, 0); step(1, 0)
	step(0, -1) -- north: follower walks east into the tile below the player
	frames(2)
	local x, y, _, row = anchor()
	eq(x, PLAYER_X, "below the player")
	eq(y, PLAYER_BOTTOM + 16, "one tile south")
	eq(row, 3, "it walked east to get there")
	step(0, -1)
	frames(2)
	local _, _, _, row2 = anchor()
	eq(row2, 5, "now walking north")
end

function T.step_back_into_follower()
	start("emerald")
	step(1, 0); step(1, 0)
	step(-1, 0) -- reverse into the follower's tile: it swaps behind
	frames(2)
	local x, _, _, row = anchor()
	eq(x, PLAYER_X + 16, "now east of the player")
	eq(row, 7, "facing left")
end

function T.hides_when_surfing()
	start("emerald")
	step(1, 0); frames(2)
	if not lastDraw then fail("expected a follower") end
	w8(G.playerAvatar, 0x08) -- surfing
	frame()
	eq(lastDraw, nil, "cleared at once while surfing")
	w8(G.playerAvatar, 0x01)
	frames(2)
	if not lastDraw then fail("back after surfing") end
end

function T.hides_in_battle_and_menus()
	start("emerald")
	step(1, 0); frames(2)
	inBattle = true; frame()
	eq(lastDraw, nil, "hidden in battle")
	inBattle = false; frames(2)
	if not lastDraw then fail("back after battle") end
	w32(G.gMain + 4, 0x08000001) -- some other screen (bag, summary...)
	frame()
	eq(lastDraw, nil, "hidden off the overworld")
	w32(G.gMain + 4, G.overworld); frames(2)
	if not lastDraw then fail("back on the overworld") end
end

function T.warp_resets()
	start("emerald")
	step(1, 0); frames(2)
	player.mapNum = 9; player.x, player.y = 3, 4; syncPlayer()
	frames(2)
	eq(lastDraw, nil, "hidden after a map change")
	step(0, 1); frames(2)
	local _, y, _, row = anchor()
	eq(y, PLAYER_BOTTOM - 16, "behind (north of) the player after the first step")
	eq(row, 1, "facing down")
	-- teleport on the same map (e.g. warp pad): reset as well
	player.x = player.x + 7; syncPlayer(); frames(2)
	eq(lastDraw, nil, "hidden after a jump")
end

function T.ledge_jump()
	start("emerald")
	step(0, 1)
	step(0, 2) -- ledge: two tiles in one movement, 32 px of scrolling
	frames(2)
	local _, y = anchor()
	eq(y, PLAYER_BOTTOM - 16, "lands one tile behind")
end

function T.no_lead()
	start("emerald")
	leadId = nil
	step(1, 0); frames(2)
	eq(lastDraw, nil, "nothing to draw without a lead")
	leadId = 25
end

function T.static_icon_fallback()
	start("emerald")
	SpriteData.WalkingPals = {}
	step(1, 0); frames(2)
	if not lastDraw or lastDraw.path ~= "images/pokemon/25.gif" then fail("expected the static icon, got %s", lastDraw and lastDraw.path) end
	local x, y = anchor()
	eq(x, PLAYER_X - 16, "icon x"); eq(y, PLAYER_BOTTOM, "icon y")
	SpriteData.WalkingPals = WALKING_PALS
end

function T.frlg_v10_and_v11()
	for _, name in ipairs({ "frlg10", "frlg11" }) do
		start(name)
		step(-1, 0); frames(2)
		local x, _, _, row = anchor()
		eq(x, PLAYER_X + 16, name .. " follower east of player")
		eq(row, 7, name .. " facing left")
	end
end

function T.other_games_do_nothing()
	start("emerald")
	GameSettings.game = 4 -- a game number the Tracker doesn't have
	step(1, 0); frames(2)
	eq(lastDraw, nil, "no drawing on an unknown game")
	GameSettings.game = 2
	GameSettings.language = "Spanish"
	step(1, 0); frames(2)
	eq(lastDraw, nil, "no drawing on non-English ROMs")
	GameSettings.language = "English"
end

function T.not_a_player_object()
	start("emerald")
	w32(G.objectEvents, 0x1) -- active but no isPlayer bit: wrong addresses / unknown ROM
	step(1, 0); frames(2)
	eq(lastDraw, nil, "refuses to draw from unrecognised memory")
end

function T.redraw_throttle()
	start("emerald")
	step(1, 0)
	requested = 0
	step(1, 0) -- 10 frames
	if requested > 6 then fail("too many redraws during one step: %d", requested) end
	if requested < 3 then fail("too few redraws to animate: %d", requested) end
	requested = 0
	frames(120) -- standing still: idle animation only
	if requested > 40 then fail("too many idle redraws: %d", requested) end
end

function T.never_writes_memory()
	for _, name in ipairs({ "emerald", "frlg11", "ruby11", "sapphire10" }) do
		start(name)
		step(1, 0); step(0, 1); step(-1, 0); frames(60)
		w8(G.playerAvatar, 0x08); frames(5)
	end
	ext.unload()
	eq(writes, 0, "memory writes")
	if reads == 0 then fail("expected memory reads") end
end

function T.frame_index()
	eq(Core.frameIndex({ 8, 10, 8, 10 }, 0), 1, "t0")
	eq(Core.frameIndex({ 8, 10, 8, 10 }, 8), 2, "t8")
	eq(Core.frameIndex({ 8, 10, 8, 10 }, 35), 4, "t35")
	eq(Core.frameIndex({ 8, 10, 8, 10 }, 36), 1, "wraps")
	eq(Core.feet(25, "walk") ~= nil, true, "feet table has Pikachu")
	eq(Core.feet(9999, "walk"), 6, "default feet")
end

function T.hides_in_start_menu()
	-- the Tracker's own Program.inStartMenu stays false unless "Display repel usage" is on
	start("emerald")
	step(1, 0); frames(2)
	if not lastDraw then fail("expected a follower") end
	menuWindow = 1; frame()
	eq(lastDraw, nil, "hidden with the start menu open")
	menuWindow = 0; frames(3)
	eq(lastDraw, nil, "still hidden while the menu flag blinks")
	menuWindow = 1; frames(2); menuWindow = 0
	frames(ext.Settings.menuHold + 3)
	if not lastDraw then fail("back after the menu closes") end
	GameSettings.sStartMenuWindowId = nil -- a game without the symbol: never crashes, never hides
	menuWindow = 1; frames(3)
	if not lastDraw then fail("no start menu symbol: stays") end
	GameSettings.sStartMenuWindowId = 0x0203CD8C; menuWindow = 0
end

function T.player_stays_in_front()
	start("emerald")
	step(0, 1); frames(2) -- walking down: the follower is north, its feet at the player's head
	local x, y = anchor()
	eq(x, PLAYER_X, "same column"); eq(y, PLAYER_BOTTOM - 16, "one tile up")
	local l = lastDraw
	local covered = 0
	for _, d in ipairs(draws) do
		if d.dx < PLAYER_X + 7 and d.dx + d.w > PLAYER_X - 7 and d.dy < PLAYER_BOTTOM and d.dy + d.h > PLAYER_BOTTOM - 29 then
			covered = covered + 1
		end
		-- every piece is cut from the same frame at the same offset
		eq(d.sx - l.sx, d.dx - l.dx, "piece x offset"); eq(d.sy - l.sy, d.dy - l.dy, "piece y offset")
	end
	eq(covered, 0, "no piece covers the player")
	if #draws < 2 then fail("expected the frame split around the player, got %d piece(s)", #draws) end
	local area = 0
	for _, d in ipairs(draws) do area = area + d.w * d.h end
	if area >= l.w * l.h then fail("nothing cut out") end
	-- walking west: the follower is east, beside the player; still behind it
	step(-1, 0); step(-1, 0); frames(2)
	for _, d in ipairs(draws) do
		if d.dx < PLAYER_X + 7 and d.dx + d.w > PLAYER_X - 7 and d.dy < PLAYER_BOTTOM and d.dy + d.h > PLAYER_BOTTOM - 29 then
			fail("a piece covers the player while walking west")
		end
	end
	-- walking up: the follower is south, in front of the player: drawn whole
	step(0, -1); step(0, -1); frames(2)
	eq(#draws, 1, "whole when south of the player")
end

function T.pieces_outside_player()
	local l = { sx = 32, sy = 0, w = 32, h = 40, dx = 104, dy = 50 }
	eq(#Core.pieces(l, { px = 120, pb = 96, south = true }), 1, "south: whole")
	eq(#Core.pieces(l, { px = 200, pb = 96 }), 1, "far away: whole")
	local p = Core.pieces(l, { px = 120, pb = 96 })
	-- player box x 113..127, y 67..96 overlaps the frame's x 113..127 and y 67..90
	eq(#p, 3, "above, left and right parts")
	eq(p[1].h, 17, "top band down to the player's head"); eq(p[1].sx, 32, "top band source x")
	eq(p[2].w, 9, "left part up to the player's box"); eq(p[3].dx, 127, "right part after it")
	eq(p[3].sx, 32 + 23, "right part source x")
end

function T.hides_under_tracker_overlays()
	start("emerald")
	step(1, 0); frames(2)
	if not lastDraw then fail("expected a follower") end
	Program.isScreenOverlayOpen = function() return true end; frame()
	eq(lastDraw, nil, "hidden under a Tracker overlay (e.g. the log viewer)")
	Program.isScreenOverlayOpen = function() return false end; frames(2)
	if not lastDraw then fail("back after the overlay closes") end
	LogOverlay = { isGameOver = true }; frame()
	eq(lastDraw, nil, "hidden on the Game Over screen")
	LogOverlay = nil; frames(2)
	if not lastDraw then fail("back after Game Over") end
	Program.isScreenOverlayOpen = function() error("boom") end; frames(2)
	if not lastDraw then fail("a failing Tracker call doesn't hide or crash it") end
	Program.isScreenOverlayOpen = nil
end

function T.ruby_sapphire_all_revisions()
	for _, name in ipairs({ "ruby10", "ruby11", "sapphire10", "sapphire11" }) do
		start(name)
		eq(lastDraw, nil, name .. " hidden until the first step")
		step(1, 0); frames(2)
		local x, y, _, row = anchor()
		eq(x, PLAYER_X - 16, name .. " follower west of player")
		eq(y, PLAYER_BOTTOM, name .. " feet on the ground")
		eq(row, 3, name .. " facing right")
		step(0, 1); frames(2)
		x, y = anchor()
		eq(x, PLAYER_X, name .. " follower above after turning south")
		w8(G.playerAvatar, 0x08); frames(3) -- surfing
		eq(lastDraw, nil, name .. " hidden while surfing")
	end
	-- an Emerald overworld callback on a Ruby ROM is not the overworld: nothing drawn
	start("ruby10")
	w32(G.gMain + 4, 0x08085E5D)
	step(1, 0); frames(2)
	eq(lastDraw, nil, "wrong callback for this game")
end

function T.rs_start_menu_by_task()
	-- Ruby/Sapphire have no start menu window id (the Tracker's isInStartMenu always says no there)
	local saved = GameSettings.sStartMenuWindowId
	GameSettings.sStartMenuWindowId = nil
	for _, name in ipairs({ "ruby10", "sapphire11" }) do
		start(name)
		step(1, 0); frames(2)
		if not lastDraw then fail(name .. ": expected a follower") end
		local t = G.tasks + 5 * 0x28           -- any task slot
		w32(t, G.taskStartMenu); w8(t + 4, 1)   -- Task_StartMenu running (menu drawing in)
		frame()
		eq(lastDraw, nil, name .. " hidden while the start menu opens")
		w32(t, G.taskStartMenuInput); frames(3)  -- the menu's input task (also runs the save dialog)
		eq(lastDraw, nil, name .. " hidden while the start menu is open")
		w8(t + 4, 0)                            -- DestroyTask clears isActive; func stays behind
		frames(ext.Settings.menuHold + 3)
		if not lastDraw then fail(name .. ": back after the menu closes") end
		w32(G.tasks, 0x08000001); w8(G.tasks + 4, 1) -- some other task running: no effect
		frames(2)
		if not lastDraw then fail(name .. ": other tasks don't hide it") end
	end
	-- the other revision's start menu address on this ROM doesn't count... but the set is shared, so check Core directly
	local g = ext.GAMES.rs
	eq(Core.startMenuTaskOpen(ext.GAMES.emerald, function() return 0 end), false, "Emerald has no task table entry")
	eq(Core.startMenuTaskOpen(g, function() return 0 end), false, "empty task list")
	GameSettings.sStartMenuWindowId = saved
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
