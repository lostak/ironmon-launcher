-- Lead Follower: an Ironmon Tracker extension that draws your lead Pokemon walking behind you in the overworld.
-- Cosmetic only. It reads game memory and never writes to it. Drawing happens on the emulator screen (BizHawk only).
-- Supports Pokemon Ruby / Sapphire (U) v1.0, v1.1 and v1.2, Emerald (U) and FireRed / LeafGreen (U) v1.0 and v1.1.
-- Uses the Tracker's own "Walking Pals" sprites (or the classic icons as a fallback): no images ship with this file.
-- Memory addresses and struct layouts come from the pret decompilations (pokeruby / pokeemerald / pokefirered .sym files).
-- License: MIT. Written for the owner's Ironmon app, 2026.
local function LeadFollower()
	local self = {}
	self.version = "1.3"
	self.name = "Lead Follower"
	self.author = "Ironmon app"
	self.description = "Your lead Pokemon walks behind you in the overworld. Purely cosmetic: it only reads game memory and draws over the screen. BizHawk only."

	--------------------------------------------------------------------------------------------------
	-- Game data (pret symbols). FRLG v1.0 and v1.1 share RAM addresses; only CB2_Overworld moves.
	--------------------------------------------------------------------------------------------------
	local GAMES = {
		-- Ruby and Sapphire share RAM addresses in every English revision; only code addresses move.
		-- Ruby/Sapphire have no start menu window id, so the start menu is found by its task instead.
		rs = {
			objectEvents = 0x030048A0, playerAvatar = 0x0202E858, sprites = 0x02020004,
			spriteOffX = 0x030024D0, spriteOffY = 0x030027E0, gMain = 0x03001770,
			cameraX = 0x0300489C, cameraY = 0x03004898,
			-- CB2_Overworld | 1: Ruby v1.0, Ruby v1.1/1.2, Sapphire v1.0, Sapphire v1.1/1.2
			overworldCallbacks = { [0x080543A5] = true, [0x080543C5] = true, [0x080543A9] = true, [0x080543C9] = true },
			tasks = 0x03004B20,
			-- Task_StartMenu and the start menu's input task (sub_80712B4), same four builds
			startMenuTasks = { [0x08071255] = true, [0x080712B5] = true, [0x08071275] = true, [0x080712D5] = true,
				[0x08071259] = true, [0x080712B9] = true, [0x08071279] = true, [0x080712D9] = true },
		},
		emerald = {
			objectEvents = 0x02037350, playerAvatar = 0x02037590, sprites = 0x02020630,
			spriteOffX = 0x02021BBC, spriteOffY = 0x02021BBE, gMain = 0x030022C0,
			cameraX = 0x03005DEC, cameraY = 0x03005DE8,
			overworldCallbacks = { [0x08085E5D] = true }, -- CB2_Overworld | 1 (thumb)
		},
		frlg = {
			objectEvents = 0x02036E38, playerAvatar = 0x02037078, sprites = 0x0202063C,
			spriteOffX = 0x02021BC8, spriteOffY = 0x02021BCA, gMain = 0x030030F0,
			cameraX = 0x0300506C, cameraY = 0x03005068,
			overworldCallbacks = { [0x080565B5] = true, [0x080565C9] = true }, -- FR/LG v1.0, v1.1
		},
	}
	local OBJECT_EVENT_SIZE, SPRITE_SIZE = 0x24, 0x44
	local AVATAR_FLAG_SURFING, AVATAR_FLAG_UNDERWATER = 0x08, 0x10
	local OBJ_FLAG_ACTIVE, OBJ_FLAG_INVISIBLE, OBJ_FLAG_IS_PLAYER = 0x1, 0x2000, 0x10000
	-- Walking Pals sheets have 8 rows: 1 down, 2 down-right, 3 right, 4 up-right, 5 up, 6 up-left, 7 left, 8 down-left
	local ROW = { down = 1, right = 3, up = 5, left = 7 }
	local DIR_TO_ROW = { [1] = ROW.down, [2] = ROW.up, [3] = ROW.left, [4] = ROW.right } -- game DIR_SOUTH/NORTH/WEST/EAST

	self.Settings = {
		redrawEvery = 2,   -- frames between redraws while the follower moves (1 = smoothest, higher = lighter)
		groundOffset = 2,  -- pixels above the bottom of the tile where the follower's feet stand
		snapAfter = 40,    -- frames to wait for the camera before snapping a step complete
		menuHold = 8,      -- frames to stay hidden after the start menu was last seen (its flag blinks off briefly)
	}
	-- The player's sprite box (relative to its center x and feet y): the follower is drawn behind it
	-- unless it stands south of the player, so it never covers the player's head or back
	local PLAYER_BOX = { left = -7, right = 7, top = -29 }

	-- Where the feet are in each Walking Pals frame: pixels below the frame's center, "species:walk,idle".
	-- Measured once from the Tracker's own sprite sheets (numbers only, no image data).
	local FEET_DATA = "1:9,7;2:9,8;3:11,11;4:7,6;5:8,6;6:8,8;7:6,5;8:9,6;9:8,5;10:8,7;11:7,8;12:3,1;13:5,5;14:4,4;15:4,4;16:9,7;17:8,6;18:8,6;19:16,7;20:6,6;21:9,7;22:5,8;23:11,8;24:10,8;25:6,5;26:7,6;27:7,6;28:8,8;29:14,7;30:8,7;31:7,6;32:15,11;33:11,8;34:8,5;35:6,6;36:6,6;37:9,8;38:10,7;39:8,6;40:7,6;41:-1,3;42:1,1;43:6,6;44:6,6;45:6,6;46:9,9;47:11,8;48:8,6;49:4,2;50:10,9;51:12,12;52:6,6;53:9,8;54:7,7;55:8,8;56:6,5;57:7,7;58:10,6;59:11,7;60:8,6;61:7,6;62:9,6;63:5,2;64:7,0;65:7,5;66:7,5;67:9,6;68:8,6;69:6,6;70:9,8;71:3,5;72:4,4;73:6,5;74:5,8;75:6,6;76:7,6;77:10,8;78:10,10;79:10,10;80:7,7;81:2,3;82:5,5;83:8,8;84:10,7;85:9,8;86:9,6;87:10,6;88:11,10;89:9,8;90:8,9;91:7,7;92:5,3;93:5,3;94:7,10;95:7,5;96:6,6;97:7,6;98:13,5;99:15,7;100:8,5;101:11,7;102:10,10;103:6,6;104:8,7;105:7,8;106:9,7;107:7,13;108:8,8;109:3,3;110:7,7;111:10,8;112:7,6;113:7,6;114:8,7;115:6,7;116:1,2;117:2,2;118:6,6;119:5,4;120:7,5;121:5,8;122:8,8;123:8,8;124:8,8;125:7,7;126:7,7;127:8,7;128:13,8;129:11,11;130:2,1;131:11,10;132:12,7;133:11,6;134:10,8;135:10,8;136:9,7;137:5,6;138:10,7;139:7,6;140:8,7;141:11,7;142:3,5;143:7,6;144:12,12;145:2,2;146:16,17;147:10,8;148:13,13;149:6,6;150:6,6;151:3,2;152:8,6;153:9,9;154:7,7;155:6,4;156:11,10;157:7,5;158:6,6;159:5,5;160:9,6;161:7,6;162:11,6;163:7,6;164:5,6;165:2,2;166:0,0;167:10,9;168:11,8;169:1,1;170:7,7;171:5,5;172:5,5;173:6,6;174:7,6;175:6,6;176:7,6;177:9,7;178:8,6;179:9,7;180:5,5;181:6,6;182:9,8;183:6,6;184:6,6;185:5,5;186:6,6;187:2,5;188:3,6;189:2,5;190:6,6;191:4,4;192:6,6;193:3,3;194:6,6;195:7,5;196:9,7;197:10,8;198:8,6;199:8,8;200:3,3;201:1,1;202:9,7;203:9,9;204:5,5;205:2,2;206:12,12;207:3,3;208:3,2;209:7,5;210:8,6;211:3,3;212:8,9;213:11,11;214:8,5;215:8,6;216:7,6;217:7,7;218:9,9;219:10,11;220:8,7;221:8,7;222:6,6;223:3,3;224:16,14;225:7,7;226:9,8;227:3,8;228:11,9;229:13,10;230:4,4;231:8,7;232:8,9;233:3,6;234:11,9;235:7,6;236:5,5;237:8,6;238:6,5;239:5,5;240:7,6;241:7,6;242:6,7;243:11,11;244:10,8;245:12,10;246:8,6;247:8,4;248:8,8;249:2,8;250:9,9;251:2,1;252:15,15;277:9,6;278:7,7;279:8,6;280:8,6;281:7,5;282:8,6;283:9,6;284:8,8;285:8,6;286:9,7;287:10,10;288:15,9;289:15,16;290:9,9;291:4,4;292:5,3;293:8,8;294:2,2;295:8,6;296:7,8;297:6,6;298:6,6;299:7,7;300:7,7;301:11,9;302:4,4;303:0,0;304:8,7;305:8,8;306:7,7;307:7,5;308:7,6;309:2,3;310:3,2;311:8,8;312:2,2;313:7,7;314:15,12;315:10,6;316:8,7;317:8,6;318:4,4;319:3,5;320:8,8;321:9,7;322:8,7;323:10,10;324:5,5;325:2,2;326:8,8;327:9,8;328:4,4;329:14,9;330:4,5;331:4,4;332:8,6;333:5,8;334:3,2;335:8,6;336:9,9;337:9,7;338:9,7;339:10,9;340:10,14;341:7,6;342:10,6;343:15,9;344:8,5;345:7,6;346:8,6;347:3,3;348:1,1;349:4,3;350:8,6;351:5,5;352:5,5;353:5,5;354:5,5;355:8,11;356:5,7;357:5,5;358:4,4;359:10,5;360:5,5;361:5,3;362:8,6;363:7,7;364:11,10;365:10,7;366:9,6;367:11,9;368:9,7;369:9,7;370:7,6;371:8,6;372:10,8;373:7,7;374:7,7;375:5,2;376:11,11;377:2,2;378:4,2;379:8,8;380:11,6;381:5,4;382:8,7;383:9,8;384:10,7;385:2,2;386:6,6;387:6,5;388:7,7;389:6,6;390:14,13;391:9,6;392:6,5;393:9,6;394:7,6;395:5,5;396:9,7;397:4,10;398:2,2;399:6,6;400:12,8;401:8,7;402:1,6;403:8,11;404:11,11;405:13,9;406:9,10;407:10,9;408:6,5;409:4,2;410:4,4;411:2,2"
	local FEET = {}
	for id, walk, idle in FEET_DATA:gmatch("(%d+):(%-?%d+),(%-?%d+)") do
		FEET[tonumber(id)] = { walk = tonumber(walk), idle = tonumber(idle) }
	end
	local DEFAULT_FEET = 6

	--------------------------------------------------------------------------------------------------
	-- Pure logic (no Tracker or BizHawk calls), exposed as self.Core for tests
	--------------------------------------------------------------------------------------------------
	local Core = {}
	self.Core = Core

	local function s16(v)
		v = v % 0x10000
		return v >= 0x8000 and v - 0x10000 or v
	end
	local function s8(v)
		v = v % 0x100
		return v >= 0x80 and v - 0x100 or v
	end
	Core.s16, Core.s8 = s16, s8

	-- Reads everything the follower needs for one frame. `read` = function(addr, size) -> unsigned int.
	function Core.readFrame(g, read)
		local f = {}
		f.callback2 = read(g.gMain + 4, 4)
		f.overworld = g.overworldCallbacks[f.callback2] == true
		local avatar = g.playerAvatar
		f.avatarFlags = read(avatar + 0, 1)
		f.tileTransition = read(avatar + 3, 1)
		f.playerSpriteId = read(avatar + 4, 1)
		local objId = read(avatar + 5, 1)
		if objId >= 16 then
			f.valid = false
			return f
		end
		local obj = g.objectEvents + objId * OBJECT_EVENT_SIZE
		local flags = read(obj, 4)
		f.valid = (flags & OBJ_FLAG_ACTIVE) ~= 0 and (flags & OBJ_FLAG_IS_PLAYER) ~= 0
		f.invisible = (flags & OBJ_FLAG_INVISIBLE) ~= 0
		f.mapNum, f.mapGroup = read(obj + 0x09, 1), read(obj + 0x0A, 1)
		f.x, f.y = s16(read(obj + 0x10, 2)), s16(read(obj + 0x12, 2))
		f.prevX, f.prevY = s16(read(obj + 0x14, 2)), s16(read(obj + 0x16, 2))
		f.facing = read(obj + 0x18, 1) & 0x0F
		f.camX, f.camY = s16(read(g.cameraX, 2)), s16(read(g.cameraY, 2))
		local spr = g.sprites + read(obj + 0x04, 1) * SPRITE_SIZE
		local coordOffset = (read(spr + 0x3E, 1) & 0x02) ~= 0
		local offX = coordOffset and s16(read(g.spriteOffX, 2)) or 0
		local offY = coordOffset and s16(read(g.spriteOffY, 2)) or 0
		f.screenX = s16(read(spr + 0x20, 2)) + s16(read(spr + 0x24, 2)) + offX       -- sprite center
		f.screenY = s16(read(spr + 0x22, 2)) + s16(read(spr + 0x26, 2)) + offY
		f.screenBottom = f.screenY - s8(read(spr + 0x29, 1))                          -- center + half height
		return f
	end

	-- Ruby/Sapphire: is the start menu (or its save dialog) running? Looks for its task in gTasks.
	local TASK_SIZE, NUM_TASKS = 0x28, 16
	function Core.startMenuTaskOpen(g, read)
		if not g.tasks then return false end
		for i = 0, NUM_TASKS - 1 do
			local t = g.tasks + i * TASK_SIZE
			if read(t + 4, 1) ~= 0 and g.startMenuTasks[read(t, 4)] then return true end
		end
		return false
	end
	self.GAMES = GAMES

	function Core.newState()
		return { map = nil, fx = nil, fy = nil, from = nil, to = nil, lastX = nil, lastY = nil,
			stepCam = nil, stepLen = 16, stepAxis = "x", stepFrames = 0, progress = 1, row = ROW.down, hidden = true }
	end

	local function reset(st, f)
		st.map = f.mapGroup * 256 + f.mapNum
		st.fx, st.fy = f.x, f.y
		st.from, st.to = { x = f.x, y = f.y }, { x = f.x, y = f.y }
		st.lastX, st.lastY = f.x, f.y
		st.progress, st.hidden = 1, true -- appears once the player takes a step
		st.row = DIR_TO_ROW[f.facing] or ROW.down
	end

	local function rowFor(dx, dy, fallback)
		if dx > 0 then return ROW.right elseif dx < 0 then return ROW.left
		elseif dy > 0 then return ROW.down elseif dy < 0 then return ROW.up end
		return fallback
	end

	-- Advances the follower one frame. Returns nil when it shouldn't be drawn, else a draw description:
	-- { x, y (anchor: horizontal center, bottom), row, moving }
	function Core.step(st, f, settings)
		settings = settings or self.Settings
		if not f.valid then
			st.map = nil
			return nil
		end
		local map = f.mapGroup * 256 + f.mapNum
		if st.map == nil or st.map ~= map then
			reset(st, f)
		end
		if f.x ~= st.lastX or f.y ~= st.lastY then
			local dx, dy = f.x - st.lastX, f.y - st.lastY
			if math.abs(dx) + math.abs(dy) > 2 or (dx ~= 0 and dy ~= 0) then
				reset(st, f) -- warp, teleport, or something we can't animate
			else
				-- settle any step still in progress, then follow into the tile the player just left
				if st.progress < 1 then st.fx, st.fy = st.to.x, st.to.y end
				st.from = { x = st.fx, y = st.fy }
				-- the tile right behind the player (after a two-tile ledge jump that's the ledge, not the takeoff tile)
				local ux = dx > 0 and 1 or (dx < 0 and -1 or 0)
				local uy = dy > 0 and 1 or (dy < 0 and -1 or 0)
				st.to = { x = f.x - ux, y = f.y - uy }
				if st.from.x == f.x and st.from.y == f.y then st.from = { x = st.to.x, y = st.to.y } end
				st.stepCam = { x = f.camX, y = f.camY }
				st.stepLen = 16 * math.max(math.abs(dx), math.abs(dy))
				st.stepAxis = dx ~= 0 and "x" or "y"
				st.stepFrames = 0
				st.progress = 0
				st.stepDX, st.stepDY = dx, dy
				st.hidden = false
				st.row = rowFor(st.to.x - st.from.x, st.to.y - st.from.y, DIR_TO_ROW[f.facing] or st.row)
			end
			st.lastX, st.lastY = f.x, f.y
		end

		-- How far through the step are we? The camera scrolls exactly stepLen pixels per step.
		local playerTileX, playerTileY = f.x, f.y
		if st.progress < 1 then
			st.stepFrames = st.stepFrames + 1
			local moved = st.stepAxis == "x" and math.abs(s16(f.camX - st.stepCam.x)) or math.abs(s16(f.camY - st.stepCam.y))
			st.progress = math.min(1, moved / st.stepLen)
			if (f.tileTransition == 0 and st.stepFrames > 2 and moved == 0) or st.stepFrames > settings.snapAfter then
				st.progress = 1
			end
			-- player is still between its tiles: measure everything from where it is drawn right now
			playerTileX = f.x - st.stepDX * (1 - st.progress)
			playerTileY = f.y - st.stepDY * (1 - st.progress)
			if st.progress >= 1 then st.fx, st.fy = st.to.x, st.to.y end
		end
		local fx = st.from.x + (st.to.x - st.from.x) * st.progress
		local fy = st.from.y + (st.to.y - st.from.y) * st.progress
		if st.progress >= 1 then fx, fy = st.fx, st.fy end

		if st.hidden or not f.overworld or f.invisible
			or (f.avatarFlags & (AVATAR_FLAG_SURFING | AVATAR_FLAG_UNDERWATER)) ~= 0
			or (fx == playerTileX and fy == playerTileY) then
			return nil
		end
		return {
			x = math.floor(f.screenX + (fx - playerTileX) * 16 + 0.5),
			y = math.floor(f.screenBottom + (fy - playerTileY) * 16 + 0.5),
			row = st.row,
			moving = st.progress < 1,
			px = f.screenX, pb = f.screenBottom, -- the player's sprite, for drawing the follower behind it
			south = fy > playerTileY,
		}
	end

	-- Which frame of an animation (durations in frames) to show at a frame counter
	function Core.frameIndex(durations, counter)
		local total = 0
		for _, d in ipairs(durations) do total = total + d end
		if total <= 0 then return 1 end
		local t = counter % total
		for i, d in ipairs(durations) do
			if t < d then return i end
			t = t - d
		end
		return 1
	end

	function Core.feet(species, kind)
		local f = FEET[species]
		return f and f[kind] or DEFAULT_FEET
	end

	-- Source rectangle and destination for one draw. `sheet` = { w, h, durations } or nil (static icon);
	-- `kind` = "walk" or "idle". Walking Pals frames are centered on the Pokemon, so the frame is placed
	-- to stand the measured feet on the ground line.
	function Core.layout(draw, sheet, kind, counter, settings)
		settings = settings or self.Settings
		local ground = draw.y - settings.groundOffset
		if sheet then
			local idx = Core.frameIndex(sheet.durations, counter)
			local centerY = ground - Core.feet(draw.species, kind)
			return { sx = sheet.w * (idx - 1), sy = sheet.h * (draw.row - 1), w = sheet.w, h = sheet.h, frame = idx,
				dx = draw.x - sheet.w // 2, dy = centerY - sheet.h // 2 }
		end
		-- static 32x32 icon (feet near the bottom): two-frame hop while walking
		local idx = (draw.moving and (counter // 8) % 2 == 1) and 2 or 1
		return { sx = 0, sy = 0, w = 32, h = 32, frame = idx, dx = draw.x - 16, dy = ground - 30 - (idx - 1) * 2 }
	end

	-- The follower image split into the parts not covered by the player's sprite box (up to 4 rectangles),
	-- so the player stays in front. A follower south of the player is in front of it: drawn whole.
	function Core.pieces(l, draw)
		local full = { sx = l.sx, sy = l.sy, w = l.w, h = l.h, dx = l.dx, dy = l.dy }
		if draw.south or draw.px == nil then return { full } end
		local bx0, bx1 = draw.px + PLAYER_BOX.left, draw.px + PLAYER_BOX.right
		local by0, by1 = draw.pb + PLAYER_BOX.top, draw.pb
		local ix0, ix1 = math.max(l.dx, bx0), math.min(l.dx + l.w, bx1)
		local iy0, iy1 = math.max(l.dy, by0), math.min(l.dy + l.h, by1)
		if ix0 >= ix1 or iy0 >= iy1 then return { full } end
		local out = {}
		local function add(x0, y0, x1, y1)
			if x1 > x0 and y1 > y0 then
				out[#out + 1] = { sx = l.sx + (x0 - l.dx), sy = l.sy + (y0 - l.dy), w = x1 - x0, h = y1 - y0, dx = x0, dy = y0 }
			end
		end
		add(l.dx, l.dy, l.dx + l.w, iy0)               -- above the player
		add(l.dx, iy1, l.dx + l.w, l.dy + l.h)         -- below
		add(l.dx, iy0, ix0, iy1)                       -- left of it
		add(ix1, iy0, l.dx + l.w, iy1)                 -- right of it
		return out
	end

	--------------------------------------------------------------------------------------------------
	-- Tracker integration
	--------------------------------------------------------------------------------------------------
	local state = Core.newState()
	local lastKey, framesSinceDraw, counter = nil, 0, 0
	local current = nil -- what afterRedraw should draw
	local menuFrames = 999 -- frames since the start menu was last open

	local function gameData()
		if GameSettings == nil or GameSettings.language ~= "English" then return nil end
		if GameSettings.game == 1 then return GAMES.rs end
		if GameSettings.game == 2 then return GAMES.emerald end
		if GameSettings.game == 3 then return GAMES.frlg end
		return nil
	end

	local function readMem(addr, size)
		if size == 1 then return Memory.readbyte(addr) end
		if size == 2 then return Memory.readword(addr) end
		return Memory.readdword(addr)
	end

	-- The Tracker only refreshes Program.inStartMenu with some options on, so ask the game directly
	-- (Emerald and FRLG keep the start menu's window id; Ruby/Sapphire don't, so look for its task)
	local function startMenuOpen()
		if Program.inStartMenu then return true end
		local g = gameData()
		if g and g.tasks then
			local ok, open = pcall(Core.startMenuTaskOpen, g, readMem)
			return ok and open == true
		end
		if Program.isInStartMenu and GameSettings.sStartMenuWindowId then
			local ok, open = pcall(Program.isInStartMenu)
			return ok and open == true
		end
		return false
	end
	self.startMenuOpen = startMenuOpen

	-- The Tracker's own screens drawn over the game (log viewer, Game Over...): the follower would sit on top of them
	local function trackerCoversGame()
		local ok, covered = pcall(function()
			return (Program.isScreenOverlayOpen and Program.isScreenOverlayOpen())
				or (LogOverlay ~= nil and LogOverlay.isGameOver == true)
		end)
		return ok and covered and true or false
	end
	self.trackerCoversGame = trackerCoversGame

	local function leadSpecies()
		local mon = Tracker.getPokemon(1, true)
		if mon == nil or (mon.isEgg == 1 or mon.isEgg == true) then return nil end
		local id = mon.pokemonID
		if id == nil or (PokemonData.isValid and not PokemonData.isValid(id)) then return nil end
		return id
	end

	-- Returns sheet, kind, image path for the follower's current animation
	local function sheetFor(draw)
		local id = draw.species
		local pals = SpriteData and SpriteData.WalkingPals and SpriteData.WalkingPals[id]
		if not pals or not (pals.walk or pals.idle) then
			return nil, "icon", FileManager.buildImagePath("pokemon", tostring(id), ".gif")
		end
		local kind = draw.moving and "walk" or "idle"
		if not pals[kind] then kind = pals.walk and "walk" or "idle" end
		return pals[kind], kind, FileManager.buildImagePath("spritesWalkingPals", kind .. FileManager.slash .. tostring(id), ".png")
	end
	self.sheetFor = sheetFor

	function self.afterEachFrame()
		if not Main.IsOnBizhawk() then return end
		local g = gameData()
		if g == nil or (Program.isValidMapLocation and not Program.isValidMapLocation()) then
			current = nil
		else
			local ok, result = pcall(function()
				local f = Core.readFrame(g, readMem)
				local draw = Core.step(state, f, self.Settings)
				if startMenuOpen() then menuFrames = 0 else menuFrames = menuFrames + 1 end
				if draw == nil or Battle.inActiveBattle() or menuFrames <= self.Settings.menuHold or trackerCoversGame() then
					return nil
				end
				local id = leadSpecies()
				if id == nil then return nil end
				draw.species = id
				return draw
			end)
			current = ok and result or nil
		end
		counter = counter + 1
		framesSinceDraw = framesSinceDraw + 1
		local key = "none"
		if current then
			local sheet, kind = sheetFor(current)
			local l = Core.layout(current, sheet, kind, counter, self.Settings)
			key = table.concat({ l.dx, l.dy, l.sy, l.frame, kind, current.species, current.px, current.pb,
				tostring(current.south) }, ",")
		end
		-- BizHawk keeps the last drawing up until the Tracker repaints, so ask for a repaint whenever the
		-- follower changes (at most every `redrawEvery` frames; at once when it should disappear)
		if key ~= lastKey and (key == "none" or framesSinceDraw >= self.Settings.redrawEvery) then
			lastKey = key
			framesSinceDraw = 0
			Program.Frames.waitToDraw = 0 -- the Tracker redraws right after this hook; afterRedraw draws us
		end
	end

	function self.afterRedraw()
		self.lastLayout = nil
		if current == nil or not Main.IsOnBizhawk() then return end
		local sheet, kind, path = sheetFor(current)
		local l = Core.layout(current, sheet, kind, counter, self.Settings)
		-- keep inside the 240x160 game screen
		if l.dx + l.w < 0 or l.dy + l.h < 0 or l.dx > 240 or l.dy > 160 then return end
		self.lastLayout = { path = path, sx = l.sx, sy = l.sy, w = l.w, h = l.h, dx = l.dx, dy = l.dy }
		for _, p in ipairs(Core.pieces(l, current)) do
			pcall(Drawing.drawImageRegion, path, p.sx, p.sy, p.w, p.h, p.dx, p.dy)
		end
	end

	function self.startup()
		-- optional tuning in Settings.ini [extconfig]: Lead_Follower_RedrawEvery = 1..10
		if TrackerAPI and TrackerAPI.getExtensionSetting then
			local every = tonumber(TrackerAPI.getExtensionSetting(self.name, "RedrawEvery"))
			if every and every >= 1 and every <= 10 then self.Settings.redrawEvery = math.floor(every) end
		end
		state = Core.newState()
		lastKey, current, menuFrames = nil, nil, 999
	end

	function self.unload()
		current = nil
		if Program and Program.redraw then Program.redraw(true) end
	end

	return self
end
return LeadFollower
