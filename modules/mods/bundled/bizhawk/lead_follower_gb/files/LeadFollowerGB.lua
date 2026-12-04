-- Lead Follower (Game Boy): your lead Pokemon walks behind you in Pokemon Red, Blue, Gold, Silver and Crystal.
-- Cosmetic only. It reads game memory and never writes to it; it draws over the emulator screen (BizHawk).
-- Not for Yellow, which already has its own Pikachu following you.
-- Uses the Ironmon Tracker's "Walking Pals" sprites from the user's Tracker install (or its classic icons):
-- no images ship with this file. Memory layout from the pret disassemblies (pokered, pokegold, pokecrystal).
-- License: MIT. Written for the owner's Ironmon app, 2026.
--
-- Loaded by the Ironmon app's mods launcher script before the Gen 1/2 tracker bridge. It only registers a
-- BizHawk frame callback and returns, so other scripts keep running. Settings come from the global
-- IRONMODS_CONFIG = { game = "crystal", tracker_dir = "C:/.../Ironmon-Tracker/", scale = 0.5 }.

local LeadFollowerGB = {}
local self = LeadFollowerGB
self.name = "Lead Follower (Game Boy)"
self.version = "1.1"

--------------------------------------------------------------------------------------------------
-- Game data (pret symbol files). bank = WRAM bank for D000-DFFF addresses.
--------------------------------------------------------------------------------------------------
local GEN1 = {
	gen = 1, tilemap = 0xC3A0, partySpecies = 0xD164, inBattle = 0xD057, walkCounter = 0xCFC5,
	xCoord = 0xD362, yCoord = 0xD361, stepY = 0xC103, stepX = 0xC105, playerImage = 0xC102,
	curMap = 0xD35E, walkBikeSurf = 0xD700, facing = 0xC109,
}
local GOLD = {
	gen = 2, tilemap = 0xC3A0, partySpecies = 0xDA23, playerStruct = 0xD1FD, playerState = 0xD682,
	battleMode = 0xD116, mapGroup = 0xDA00, mapNumber = 0xDA01,
}
local CRYSTAL = {
	gen = 2, tilemap = 0xC4A0, partySpecies = 0xDCD8, playerStruct = 0xD4D6, playerState = 0xD95D,
	battleMode = 0xD22D, mapGroup = 0xDCB5, mapNumber = 0xDCB6,
}
self.GAMES = { red = GEN1, blue = GEN1, gold = GOLD, silver = GOLD, crystal = CRYSTAL }

-- Gen 2 object_struct offsets
local OBJ_FLAGS1, OBJ_DIRECTION, OBJ_STEP_DURATION = 0x04, 0x08, 0x0A
local OBJ_MAP_X, OBJ_MAP_Y, OBJ_LAST_MAP_X, OBJ_LAST_MAP_Y = 0x10, 0x11, 0x12, 0x13
local PLAYER_SURF, PLAYER_SURF_PIKA = 4, 8

-- Gen 1 keeps Pokemon by an internal index, not their Pokedex number: "index:dex"
local GEN1_DEX_DATA = "1:112,2:115,3:32,4:35,5:21,6:100,7:34,8:80,9:2,10:103,11:108,12:102,13:88,14:94,15:29,16:31,17:104,18:111,19:131,20:59,21:151,22:130,23:90,24:72,25:92,26:123,27:120,28:9,29:127,30:114,33:58,34:95,35:22,36:16,37:79,38:64,39:75,40:113,41:67,42:122,43:106,44:107,45:24,46:47,47:54,48:96,49:76,51:126,53:125,54:82,55:109,57:56,58:86,59:50,60:128,64:83,65:48,66:149,70:84,71:60,72:124,73:146,74:144,75:145,76:132,77:52,78:98,82:37,83:38,84:25,85:26,88:147,89:148,90:140,91:141,92:116,93:117,96:27,97:28,98:138,99:139,100:39,101:40,102:133,103:136,104:135,105:134,106:66,107:41,108:23,109:46,110:61,111:62,112:13,113:14,114:15,116:85,117:57,118:51,119:49,120:87,123:10,124:11,125:12,126:68,128:55,129:97,130:42,131:150,132:143,133:129,136:89,138:99,139:91,141:101,142:36,143:110,144:53,145:105,147:93,148:63,149:65,150:17,151:18,152:121,153:1,154:3,155:73,157:118,158:119,163:77,164:78,165:19,166:20,167:33,168:30,169:74,170:137,171:142,173:81,176:4,177:7,178:5,179:8,180:6,185:43,186:44,187:45,188:69,189:70,190:71"
local GEN1_DEX = {}
for i, d in GEN1_DEX_DATA:gmatch("(%d+):(%d+)") do GEN1_DEX[tonumber(i)] = tonumber(d) end
self.GEN1_DEX = GEN1_DEX

-- Feet position in each Walking Pals frame (pixels below the frame center, "species:walk,idle"),
-- the same table as the Gen 3 Lead Follower.
local FEET_DATA = "1:9,7;2:9,8;3:11,11;4:7,6;5:8,6;6:8,8;7:6,5;8:9,6;9:8,5;10:8,7;11:7,8;12:3,1;13:5,5;14:4,4;15:4,4;16:9,7;17:8,6;18:8,6;19:16,7;20:6,6;21:9,7;22:5,8;23:11,8;24:10,8;25:6,5;26:7,6;27:7,6;28:8,8;29:14,7;30:8,7;31:7,6;32:15,11;33:11,8;34:8,5;35:6,6;36:6,6;37:9,8;38:10,7;39:8,6;40:7,6;41:-1,3;42:1,1;43:6,6;44:6,6;45:6,6;46:9,9;47:11,8;48:8,6;49:4,2;50:10,9;51:12,12;52:6,6;53:9,8;54:7,7;55:8,8;56:6,5;57:7,7;58:10,6;59:11,7;60:8,6;61:7,6;62:9,6;63:5,2;64:7,0;65:7,5;66:7,5;67:9,6;68:8,6;69:6,6;70:9,8;71:3,5;72:4,4;73:6,5;74:5,8;75:6,6;76:7,6;77:10,8;78:10,10;79:10,10;80:7,7;81:2,3;82:5,5;83:8,8;84:10,7;85:9,8;86:9,6;87:10,6;88:11,10;89:9,8;90:8,9;91:7,7;92:5,3;93:5,3;94:7,10;95:7,5;96:6,6;97:7,6;98:13,5;99:15,7;100:8,5;101:11,7;102:10,10;103:6,6;104:8,7;105:7,8;106:9,7;107:7,13;108:8,8;109:3,3;110:7,7;111:10,8;112:7,6;113:7,6;114:8,7;115:6,7;116:1,2;117:2,2;118:6,6;119:5,4;120:7,5;121:5,8;122:8,8;123:8,8;124:8,8;125:7,7;126:7,7;127:8,7;128:13,8;129:11,11;130:2,1;131:11,10;132:12,7;133:11,6;134:10,8;135:10,8;136:9,7;137:5,6;138:10,7;139:7,6;140:8,7;141:11,7;142:3,5;143:7,6;144:12,12;145:2,2;146:16,17;147:10,8;148:13,13;149:6,6;150:6,6;151:3,2;152:8,6;153:9,9;154:7,7;155:6,4;156:11,10;157:7,5;158:6,6;159:5,5;160:9,6;161:7,6;162:11,6;163:7,6;164:5,6;165:2,2;166:0,0;167:10,9;168:11,8;169:1,1;170:7,7;171:5,5;172:5,5;173:6,6;174:7,6;175:6,6;176:7,6;177:9,7;178:8,6;179:9,7;180:5,5;181:6,6;182:9,8;183:6,6;184:6,6;185:5,5;186:6,6;187:2,5;188:3,6;189:2,5;190:6,6;191:4,4;192:6,6;193:3,3;194:6,6;195:7,5;196:9,7;197:10,8;198:8,6;199:8,8;200:3,3;201:1,1;202:9,7;203:9,9;204:5,5;205:2,2;206:12,12;207:3,3;208:3,2;209:7,5;210:8,6;211:3,3;212:8,9;213:11,11;214:8,5;215:8,6;216:7,6;217:7,7;218:9,9;219:10,11;220:8,7;221:8,7;222:6,6;223:3,3;224:16,14;225:7,7;226:9,8;227:3,8;228:11,9;229:13,10;230:4,4;231:8,7;232:8,9;233:3,6;234:11,9;235:7,6;236:5,5;237:8,6;238:6,5;239:5,5;240:7,6;241:7,6;242:6,7;243:11,11;244:10,8;245:12,10;246:8,6;247:8,4;248:8,8;249:2,8;250:9,9;251:2,1;252:15,15;277:9,6;278:7,7;279:8,6;280:8,6;281:7,5;282:8,6;283:9,6;284:8,8;285:8,6;286:9,7;287:10,10;288:15,9;289:15,16;290:9,9;291:4,4;292:5,3;293:8,8;294:2,2;295:8,6;296:7,8;297:6,6;298:6,6;299:7,7;300:7,7;301:11,9;302:4,4;303:0,0;304:8,7;305:8,8;306:7,7;307:7,5;308:7,6;309:2,3;310:3,2;311:8,8;312:2,2;313:7,7;314:15,12;315:10,6;316:8,7;317:8,6;318:4,4;319:3,5;320:8,8;321:9,7;322:8,7;323:10,10;324:5,5;325:2,2;326:8,8;327:9,8;328:4,4;329:14,9;330:4,5;331:4,4;332:8,6;333:5,8;334:3,2;335:8,6;336:9,9;337:9,7;338:9,7;339:10,9;340:10,14;341:7,6;342:10,6;343:15,9;344:8,5;345:7,6;346:8,6;347:3,3;348:1,1;349:4,3;350:8,6;351:5,5;352:5,5;353:5,5;354:5,5;355:8,11;356:5,7;357:5,5;358:4,4;359:10,5;360:5,5;361:5,3;362:8,6;363:7,7;364:11,10;365:10,7;366:9,6;367:11,9;368:9,7;369:9,7;370:7,6;371:8,6;372:10,8;373:7,7;374:7,7;375:5,2;376:11,11;377:2,2;378:4,2;379:8,8;380:11,6;381:5,4;382:8,7;383:9,8;384:10,7;385:2,2;386:6,6;387:6,5;388:7,7;389:6,6;390:14,13;391:9,6;392:6,5;393:9,6;394:7,6;395:5,5;396:9,7;397:4,10;398:2,2;399:6,6;400:12,8;401:8,7;402:1,6;403:8,11;404:11,11;405:13,9;406:9,10;407:10,9;408:6,5;409:4,2;410:4,4;411:2,2"
local FEET = {}
for id, walk, idle in FEET_DATA:gmatch("(%d+):(%-?%d+),(%-?%d+)") do
	FEET[tonumber(id)] = { walk = tonumber(walk), idle = tonumber(idle) }
end

-- Walking Pals rows: 1 down, 3 right, 5 up, 7 left
local ROW = { down = 1, right = 3, up = 5, left = 7 }

self.Settings = {
	scale = 0.5,        -- Walking Pals sprites are drawn for a 240x160 screen; the Game Boy's is 160x144
	groundOffset = 1,   -- pixels above the bottom of the tile where the feet stand
}

--------------------------------------------------------------------------------------------------
-- Pure logic, exposed as self.Core for tests
--------------------------------------------------------------------------------------------------
local Core = {}
self.Core = Core

local function s8(v) v = v % 256; return v >= 128 and v - 256 or v end
local function sign(v) return v > 0 and 1 or (v < 0 and -1 or 0) end

-- One frame of game state. read(addr) -> byte (any WRAM address).
-- Returns { valid, map, x, y (tile the player stands on or is leaving), moving, dx, dy, progress,
--           hide (true when the follower shouldn't show), species (Pokedex number or nil) }
function Core.readFrame(g, read)
	local f = { valid = true }
	if g.gen == 1 then
		f.map = read(g.curMap)
		f.x, f.y = read(g.xCoord), read(g.yCoord)
		local counter = read(g.walkCounter)
		local vx, vy = s8(read(g.stepX)), s8(read(g.stepY))
		-- pokered AdvancePlayerSprite: counter 8 -> 0 over a step; wXCoord/wYCoord change when it hits 0
		f.moving = counter > 0 and counter <= 8 and (vx ~= 0 or vy ~= 0)
		f.dx, f.dy = sign(vx), sign(vy)
		f.progress = f.moving and (8 - counter) / 8 or 1
		f.hide = read(g.inBattle) ~= 0 or read(g.walkBikeSurf) == 2 or read(g.playerImage) == 0xFF
		f.species = GEN1_DEX[read(g.partySpecies)]
	else
		local obj = g.playerStruct
		f.map = read(g.mapGroup) * 256 + read(g.mapNumber)
		local mx, my = read(obj + OBJ_MAP_X), read(obj + OBJ_MAP_Y)
		local lx, ly = read(obj + OBJ_LAST_MAP_X), read(obj + OBJ_LAST_MAP_Y)
		-- pokecrystal GetNextTile: MAP = LAST + step at the start, STEP_DURATION counts down,
		-- then CopyCoordsTileToLastCoordsTile at the end
		f.moving = (mx ~= lx or my ~= ly) and math.abs(mx - lx) <= 2 and math.abs(my - ly) <= 2
		f.x, f.y = lx, ly
		f.dx, f.dy = mx - lx, my - ly
		f.duration = read(obj + OBJ_STEP_DURATION)
		if not f.moving then f.x, f.y, f.dx, f.dy = mx, my, 0, 0 end
		local state = read(g.playerState)
		f.hide = read(g.battleMode) ~= 0 or state == PLAYER_SURF or state == PLAYER_SURF_PIKA
			or (read(obj + OBJ_FLAGS1) & 0x01) ~= 0 -- INVISIBLE
		local sp = read(g.partySpecies)
		f.species = (sp >= 1 and sp <= 251) and sp or nil -- 0xFD = egg, 0xFF = empty party
	end
	return f
end

function Core.newState() return { map = nil, hidden = true, stepping = false, maxDuration = 0 } end

local function rowFor(dx, dy, fallback)
	if dx > 0 then return ROW.right elseif dx < 0 then return ROW.left
	elseif dy > 0 then return ROW.down elseif dy < 0 then return ROW.up end
	return fallback
end

-- Advances one frame. Returns nil (don't draw) or { tx, ty (follower minus player, in tiles), row, moving }
function Core.step(st, f)
	if not f.valid then st.map = nil; return nil end
	if st.map ~= f.map then
		st.map, st.px, st.py, st.fx, st.fy = f.map, f.x, f.y, f.x, f.y
		st.hidden, st.stepping, st.row = true, false, ROW.down
	end
	-- a jump we didn't see as steps (warp pad, fly, fall): start over
	if not st.stepping and (f.x ~= st.px or f.y ~= st.py) then
		if math.abs(f.x - st.px) + math.abs(f.y - st.py) > 2 or f.moving then
			st.px, st.py, st.fx, st.fy, st.hidden = f.x, f.y, f.x, f.y, true
		else -- a step finished between our frames
			st.fx, st.fy, st.px, st.py = st.px, st.py, f.x, f.y
		end
	end
	if f.moving and not st.stepping then
		st.stepping = true
		st.fromX, st.fromY = st.fx, st.fy
		if st.fromX == f.x + f.dx and st.fromY == f.y + f.dy then st.fromX, st.fromY = f.x, f.y end -- reversing
		st.dx, st.dy = f.dx, f.dy
		st.maxDuration = 0
		st.hidden = false
		st.row = rowFor(f.x - st.fromX, f.y - st.fromY, rowFor(f.dx, f.dy, st.row))
	end
	local progress = 1
	if st.stepping then
		if f.moving then
			if f.duration then -- Gen 2: duration counts down from the step's length
				st.maxDuration = math.max(st.maxDuration, f.duration + 1)
				progress = 1 - f.duration / st.maxDuration
			else
				progress = f.progress
			end
		else -- step over
			st.stepping = false
			st.fx, st.fy = st.px, st.py
			st.px, st.py = f.x, f.y
		end
	end
	if st.hidden or f.hide or not f.species then return nil end
	local fx, fy, px, py
	if st.stepping then
		fx = st.fromX + (st.px - st.fromX) * progress
		fy = st.fromY + (st.py - st.fromY) * progress
		px, py = st.px + st.dx * progress, st.py + st.dy * progress
	else
		fx, fy, px, py = st.fx, st.fy, st.px, st.py
	end
	if fx == px and fy == py then return nil end
	return { tx = fx - px, ty = fy - py, row = st.row, moving = st.stepping, species = f.species }
end

-- Screen layout. The player's 16x16 block is at (64, 64) on the 160x144 screen in all five games.
function Core.layout(d, sheet, kind, counter, settings)
	settings = settings or self.Settings
	local s = settings.scale
	local cx = 72 + d.tx * 16
	local ground = 80 + d.ty * 16 - settings.groundOffset
	local l = { blockX = 64 + d.tx * 16, blockY = 64 + d.ty * 16 }
	if sheet then
		local total, idx, t = 0, 1, 0
		for _, dur in ipairs(sheet.durations) do total = total + dur end
		if total > 0 then
			t = counter % total
			for i, dur in ipairs(sheet.durations) do
				if t < dur then idx = i; break end
				t = t - dur
			end
		end
		local feet = (FEET[d.species] or {})[kind] or 6
		local w, h = sheet.w * s, sheet.h * s
		l.sx, l.sy, l.sw, l.sh = sheet.w * (idx - 1), sheet.h * (d.row - 1), sheet.w, sheet.h
		l.w, l.h, l.frame = w, h, idx
		l.x = math.floor(cx - w / 2 + 0.5)
		l.y = math.floor(ground - feet * s - h / 2 + 0.5)
	else
		local size = 32 * s * 1.5 -- the classic 32x32 icons have empty margins
		local hop = (d.moving and (counter // 8) % 2 == 1) and 1 or 0
		l.sx, l.sy, l.sw, l.sh, l.w, l.h, l.frame = 0, 0, 32, 32, size, size, hop + 1
		l.x = math.floor(cx - size / 2 + 0.5)
		l.y = math.floor(ground - size + 1 - hop)
	end
	return l
end

-- The follower split into the parts outside the player's 16x16 block (up to 4 rectangles), so the
-- player stays in front of it; a follower south of the player is in front: drawn whole. Pieces keep
-- the frame's scale (dest = source * w / sw).
local PLAYER_BLOCK = { x0 = 65, y0 = 64, x1 = 79, y1 = 80 }
function Core.pieces(l, d)
	local full = { sx = l.sx, sy = l.sy, sw = l.sw, sh = l.sh, x = l.x, y = l.y, w = l.w, h = l.h }
	if d.ty > 0 then return { full } end
	local kx, ky = l.sw / l.w, l.sh / l.h
	local ix0, ix1 = math.max(l.x, PLAYER_BLOCK.x0), math.min(l.x + l.w, PLAYER_BLOCK.x1)
	local iy0, iy1 = math.max(l.y, PLAYER_BLOCK.y0), math.min(l.y + l.h, PLAYER_BLOCK.y1)
	if ix0 >= ix1 or iy0 >= iy1 then return { full } end
	local out = {}
	local function add(x0, y0, x1, y1)
		if x1 > x0 and y1 > y0 then
			out[#out + 1] = { sx = l.sx + (x0 - l.x) * kx, sy = l.sy + (y0 - l.y) * ky, sw = (x1 - x0) * kx,
				sh = (y1 - y0) * ky, x = x0, y = y0, w = x1 - x0, h = y1 - y0 }
		end
	end
	add(l.x, l.y, l.x + l.w, iy0)
	add(l.x, iy1, l.x + l.w, l.y + l.h)
	add(l.x, iy0, ix0, iy1)
	add(ix1, iy0, l.x + l.w, iy1)
	return out
end

-- True when a menu or text box covers the follower's tile (font and box tiles are $60-$FF on the
-- tile map buffer; map tiles are $00-$5F in all five games).
function Core.covered(g, read, l)
	local x0, y0 = math.floor(l.blockX / 8), math.floor(l.blockY / 8)
	for ty = y0, y0 + 1 do
		for tx = x0, x0 + 1 do
			if tx >= 0 and tx < 20 and ty >= 0 and ty < 18 and read(g.tilemap + ty * 20 + tx) >= 0x60 then
				return true
			end
		end
	end
	return false
end

--------------------------------------------------------------------------------------------------
-- BizHawk
--------------------------------------------------------------------------------------------------
local cfg = IRONMODS_CONFIG or {}
local game = self.GAMES[cfg.game or ""]
local trackerDir = (cfg.tracker_dir or ""):gsub("\\", "/")
if trackerDir ~= "" and not trackerDir:find("/$") then trackerDir = trackerDir .. "/" end
if tonumber(cfg.scale) then self.Settings.scale = tonumber(cfg.scale) end

local domain, wramSize = nil, 0
local function pickDomain()
	if domain then return domain end
	local ok, list = pcall(memory.getmemorydomainlist)
	if not ok or type(list) ~= "table" then return nil end
	for _, n in ipairs(list) do
		if n == "WRAM" then
			domain = "WRAM"
			local okSize, size = pcall(memory.getmemorydomainsize, "WRAM")
			wramSize = okSize and size or 0x2000
		end
	end
	if not domain then domain = "System Bus" end
	return domain
end

-- WRAM bank 1 at D000 (all the addresses above live in bank 0 or 1)
local function read(addr)
	local d = pickDomain()
	if d == "WRAM" then return memory.read_u8(addr - 0xC000, "WRAM") end
	return memory.read_u8(addr, "System Bus")
end

local pals = nil
local function walkingPals()
	if pals ~= nil then return pals end
	pals = false
	if trackerDir == "" then return pals end
	local env = setmetatable({}, { __index = _G })
	local chunk = loadfile(trackerDir .. "ironmon_tracker/data/SpriteData.lua", "t", env)
	if chunk and pcall(chunk) and env.SpriteData and type(env.SpriteData.WalkingPals) == "table" then
		pals = env.SpriteData.WalkingPals
	end
	return pals
end

local function sheetFor(d)
	local p = walkingPals()
	local entry = p and p[d.species]
	if entry and (entry.walk or entry.idle) then
		local kind = d.moving and "walk" or "idle"
		if not entry[kind] then kind = entry.walk and "walk" or "idle" end
		return entry[kind], kind, trackerDir .. "ironmon_tracker/images/spritesWalkingPals/" .. kind .. "/" .. d.species .. ".png"
	end
	return nil, "icon", trackerDir .. "ironmon_tracker/images/pokemon/" .. d.species .. ".gif"
end
self.sheetFor = sheetFor

local state, counter, drawn = Core.newState(), 0, false

function self.onFrame()
	counter = counter + 1
	if not game then return end
	local ok, d = pcall(function()
		local f = Core.readFrame(game, read)
		return Core.step(state, f)
	end)
	local l, path
	if ok and d then
		local sheet, kind
		sheet, kind, path = sheetFor(d)
		l = Core.layout(d, sheet, kind, counter, self.Settings)
		if Core.covered(game, read, l) then l = nil end
	end
	if drawn or l then
		pcall(gui.clearGraphics) -- BizHawk keeps drawings up until cleared
		drawn = false
	end
	if l then
		for _, p in ipairs(Core.pieces(l, d)) do
			drawn = pcall(gui.drawImageRegion, path, p.sx, p.sy, p.sw, p.sh, p.x, p.y, p.w, p.h) or drawn
		end
		self.lastLayout = l
	else
		self.lastLayout = nil
	end
end

function self.stop()
	if drawn then pcall(gui.clearGraphics) end
	drawn = false
	game = nil
end

if event and not IRONMODS_NO_REGISTER then
	if game then
		event.onframeend(self.onFrame, "LeadFollowerGB")
		if event.onexit then event.onexit(self.stop, "LeadFollowerGB_exit") end
	elseif console then
		console.log("Lead Follower (Game Boy): " .. tostring(cfg.game) .. " is not supported, so it stays off.")
	end
end

return LeadFollowerGB
