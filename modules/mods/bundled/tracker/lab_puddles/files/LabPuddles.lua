-- LabPuddles - a local-only "death puddle" overlay for the Ironmon Tracker.
--
-- Remembers the overworld tile where each of your runs ended and paints a faded red
-- puddle there on later runs, so your own graveyard builds up as you play. Everything is
-- local: no server, no monitor process, no network. History lives in a small JSON file
-- next to this script.
--
-- Settings -> Extensions -> Lab Puddles -> Options lets you choose how many of your most
-- recent run-ends are shown at once, how smoothly they follow the scrolling map (that setting
-- is what decides whether this overlay is nearly free or expensive on an older PC), and clear
-- the history.
--
-- The drawing (camera-scroll calibration + the two-ellipse splat) is adapted from the
-- death-puddle block in the Ironmon VS extension by WaffleSmacker.
local function LabPuddles()
	local self = {}
	self.version = "1.1"
	self.name = "Lab Puddles"
	self.author = "WaffleSmacker"
	self.description = "Marks where your last few runs ended with faded red puddles. Local only - no server."

	-- Auto-update support. The Tracker uses these to offer "Check for Updates" in
	-- Settings -> Extensions -> Lab Puddles.
	self.github = "WaffleSmacker/LabPuddles-IronmonExtension"
	self.url = string.format("https://github.com/%s", self.github)
	-- Must match this file's name (LabPuddles.lua) -- it's the key the Tracker uses to find
	-- and reload the extension after an update.
	local EXT_KEY = "LabPuddles"

	----------------------------------------------------------------------------
	-- Config
	----------------------------------------------------------------------------
	local FOLDER_NAME   = "LabPuddles"
	local HISTORY_FILE  = "history.json"
	local SETTINGS_FILE = "settings.json"

	-- How many run-ends we keep on disk. The "show" count is a user setting and is capped
	-- to this; keeping a few spare means raising the setting later still has data to show.
	local HISTORY_KEEP  = 50
	local SHOW_MIN, SHOW_MAX = 0, HISTORY_KEEP

	-- FRLG memory. gObjectEvents[0] is the player: +0x10/+0x12 are the tile x/y.
	-- gSpriteCoordOffset{X,Y} are the live camera scroll, used to slide the puddles
	-- smoothly with the world instead of snapping tile-to-tile.
	local OBJEVENTS = 0x02036E38
	local SCO_X     = 0x02021BC8
	local SCO_Y     = 0x02021BCA

	local PUDDLE_FILL   = 0xFFFF3030   -- ARGB red base; alpha is applied per draw
	local PB_FILL       = 0xFFFFC030   -- gold, so the personal best reads as different at a glance
	local PUDDLE_FILL_A = 70
	local PUDDLE_EDGE_A = 120
	local PUDDLE_NEAR   = 1            -- Chebyshev tile distance that reveals the info panel
	local INFO_MAX      = 3            -- info rows shown at once; extras cycle
	local CYCLE_FRAMES  = 300          -- frames per page of the info panel (~5s)
	local OFFSCREEN_PAD = 20           -- pixels of slack on the "is this puddle visible" test

	-- Redraw pacing -- the only part of this file with a real performance cost.
	--
	-- Setting Program.Frames.waitToDraw = 0 does NOT just redraw the puddles: it makes the WHOLE
	-- Tracker repaint -- every screen, the GachaMon animations, and every other installed
	-- extension's afterRedraw -- and each of those is a pile of gui.* calls crossing into
	-- Bizhawk on the emulation thread. The Tracker's idle cadence is one full repaint per 30
	-- frames (~2Hz), so pinning waitToDraw at 0 is a 30x increase in repaints. That's what drops
	-- older PCs below full speed while walking; it has nothing to do with the two ellipses.
	--
	-- perfMode caps how often we're allowed to force one. divisor N means "at most one forced
	-- redraw every N frames"; 0 means "never force one at all".
	local PERF_MODES = {
		smooth   = { divisor = 1, label = "Smooth - redraw every frame (60Hz, heaviest)" },
		balanced = { divisor = 3, label = "Balanced - redraw every 3rd frame (20Hz)" },
		off      = { divisor = 0, label = "Off - never force a redraw (lightest; puddles snap)" },
	}
	local PERF_ORDER = { "smooth", "balanced", "off" }   -- display order, heaviest first
	local PERF_BY_LABEL = {}
	for key, mode in pairs(PERF_MODES) do PERF_BY_LABEL[mode.label] = key end

	-- Oak's Lab, per the Tracker's own RouteData (map 5, trainers 326/327/328 = the rival).
	-- A lot of Kaizo runs die to that first rival fight, so the lab can silt up with puddles.
	local LAB_MAP_ID = 5

	local Defaults = {
		maxShown        = 5,      -- how many of the most recent run-ends to draw
		showInfoPanel   = true,   -- name the runs when you stand on/next to a puddle
		ignoreLabDeaths = false,  -- off by default: lab deaths ARE tracked and shown
		requireBadge    = false,  -- off by default: runs that never beat Brock still count
		showPB          = true,   -- the personal-best puddle, kept on top of the recent N
		-- "balanced" rather than "smooth": for a static decal 20Hz is near-indistinguishable
		-- from 60Hz, and costs the Tracker a third as many full repaints.
		perfMode        = "balanced",
	}
	local Settings = {}
	for k, v in pairs(Defaults) do Settings[k] = v end

	----------------------------------------------------------------------------
	-- State
	----------------------------------------------------------------------------
	local folderPath                 -- resolved in self.startup()
	local puddles = {}               -- newest-first list of run records
	local pbPuddle = nil             -- personal best (highest level), kept outside the list
	local frame = 0
	local lastPos                    -- last sane overworld tile, the thing we record on death
	local runRecorded = false        -- one record per run
	local optionsForm = nil
	-- Camera calibration (mirrors the VS extension's approach). Refreshed once per frame by
	-- updateCamera(), then read by both draw() and the on-screen test that decides whether a
	-- forced redraw is worth paying for.
	local pxStill, pyStill, scoxStill, scoyStill   -- player tile + camera scroll while at rest
	local scoxNow, scoyNow                         -- this frame's camera scroll
	local prevScox, prevScoy                       -- last frame's, for scroll detection
	local calibrated = false
	local isScrolling = false

	-- Cached result of visiblePuddles(); nil means "rebuild on next read". Declared up here so
	-- the recording functions below can invalidate it.
	local visibleCache = nil
	local function invalidateVisible() visibleCache = nil end

	local function withAlpha(color, a)
		return (a % 256) * 0x1000000 + (color % 0x1000000)
	end

	-- gSpriteCoordOffset is signed; Memory.readword hands back the raw unsigned halfword.
	local function readS16(addr)
		local ok, v = pcall(Memory.readword, addr)
		if not ok or type(v) ~= "number" then return nil end
		if v >= 0x8000 then v = v - 0x10000 end
		return v
	end

	----------------------------------------------------------------------------
	-- Persistence
	----------------------------------------------------------------------------
	local function extensionsRoot()
		local ok, p = pcall(function() return FileManager.getExtensionsFolderPath() end)
		if ok and p and p ~= "" then return p end
		return FileManager.getCustomFolderPath()
	end

	-- Creates extensions/LabPuddles/ on first run if it isn't there. Uses the Tracker's own
	-- helper rather than a raw os.execute: it trims the trailing slash (a quoted path ending
	-- in a backslash is a classic Windows command-line hazard) and uses `mkdir -p` off Windows.
	-- Returns false if the folder still isn't there afterwards, in which case folderPath is
	-- left nil and every read/write below quietly no-ops -- puddles still work for the
	-- session, they just aren't saved, rather than throwing on a nil path concatenation.
	local function ensureFolder()
		local ok = pcall(function()
			folderPath = extensionsRoot() .. FOLDER_NAME .. FileManager.slash
			if not FileManager.folderExists(folderPath) then
				FileManager.createFolder(folderPath)
			end
		end)
		local exists = false
		if ok and folderPath then
			local okCheck, res = pcall(FileManager.folderExists, folderPath)
			exists = okCheck and res == true
		end
		if not exists then
			folderPath = nil
			return false
		end
		return true
	end

	-- nil whenever the data folder isn't available; all callers bail on nil.
	local function dataFile(name)
		if not folderPath then return nil end
		return folderPath .. name
	end

	local function loadSettings()
		local path = dataFile(SETTINGS_FILE)
		if not path then return end
		local data = FileManager.decodeJsonFile(path)
		if type(data) ~= "table" then return end
		if type(data.maxShown) == "number" then
			Settings.maxShown = math.max(SHOW_MIN, math.min(SHOW_MAX, math.floor(data.maxShown)))
		end
		if type(data.showInfoPanel) == "boolean" then
			Settings.showInfoPanel = data.showInfoPanel
		end
		if type(data.ignoreLabDeaths) == "boolean" then
			Settings.ignoreLabDeaths = data.ignoreLabDeaths
		end
		if type(data.requireBadge) == "boolean" then
			Settings.requireBadge = data.requireBadge
		end
		if type(data.showPB) == "boolean" then
			Settings.showPB = data.showPB
		end
		-- Unknown/removed mode names fall through to the default rather than disabling pacing.
		if type(data.perfMode) == "string" and PERF_MODES[data.perfMode] then
			Settings.perfMode = data.perfMode
		end
	end

	local function saveSettings()
		local path = dataFile(SETTINGS_FILE)
		if not path then return end
		pcall(FileManager.encodeToJsonFile, path, {
			maxShown = Settings.maxShown,
			showInfoPanel = Settings.showInfoPanel,
			ignoreLabDeaths = Settings.ignoreLabDeaths,
			requireBadge = Settings.requireBadge,
			showPB = Settings.showPB,
			perfMode = Settings.perfMode,
		})
	end

	-- History is stored as { runs = { newest, ..., oldest }, pb = <one run> }. Wrapped in an
	-- object rather than a bare array because the Tracker's json encoder round-trips objects
	-- reliably -- and it gives the personal best somewhere to live outside the rolling list.
	local function readRecord(r)
		if type(r) ~= "table" then return nil end
		if not (tonumber(r.map) and tonumber(r.x) and tonumber(r.y)) then return nil end
		return {
			map = tonumber(r.map), x = tonumber(r.x), y = tonumber(r.y),
			when = tostring(r.when or ""),
			mon = tostring(r.mon or ""), nick = tostring(r.nick or ""),
			lvl = tonumber(r.lvl) or 0,
			-- Records written before the badge filter existed have no count. Treated as 0,
			-- so "past Brock only" hides them rather than claiming a badge we never saw.
			badges = tonumber(r.badges) or 0,
			-- v1.0 wrote a pre-baked "label" instead; keep it so old history still reads.
			label = tostring(r.label or ""),
		}
	end

	local function loadHistory()
		puddles = {}
		pbPuddle = nil
		invalidateVisible()   -- safe here: nothing reads the cache before this function returns
		local path = dataFile(HISTORY_FILE)
		if not path then return end
		local data = FileManager.decodeJsonFile(path)
		if type(data) ~= "table" then return end
		if type(data.runs) == "table" then
			for _, r in ipairs(data.runs) do
				local rec = readRecord(r)
				if rec then table.insert(puddles, rec) end
			end
		end
		pbPuddle = readRecord(data.pb)
	end

	local function saveHistory()
		while #puddles > HISTORY_KEEP do table.remove(puddles) end
		local path = dataFile(HISTORY_FILE)
		if not path then return end
		pcall(FileManager.encodeToJsonFile, path, { runs = puddles, pb = pbPuddle })
	end

	----------------------------------------------------------------------------
	-- Recording
	----------------------------------------------------------------------------
	-- True while the Tracker considers the current run lost. This is the same signal the
	-- VS extension uses, and it fires once the run-ending loss condition is met (which
	-- respects whatever "Game Over condition" the user has configured).
	local function runIsOver()
		return GameOverScreen ~= nil
			and GameOverScreen.Statuses ~= nil
			and GameOverScreen.status == GameOverScreen.Statuses.LOST
	end

	-- Remember the last believable overworld tile. Read every frame while alive, so when the
	-- run ends -- typically from a battle, where the player object still holds the tile you
	-- walked in from -- we already have the right spot.
	local function trackPosition()
		local okMap, map = pcall(function() return TrackerAPI.getMapId() end)
		if not okMap or not map or map == 0 then return end
		local okX, x = pcall(Memory.readword, OBJEVENTS + 0x10)
		local okY, y = pcall(Memory.readword, OBJEVENTS + 0x12)
		if not (okX and okY and x and y) then return end
		-- Tile coords are small; anything huge means we caught the struct mid-load.
		if x > 1000 or y > 1000 then return end
		lastPos = { map = map, x = x, y = y }
	end

	-- Which Pokemon the run died with: prefer one that has actually fainted, otherwise the
	-- lead. (In Ironmon that's almost always the same mon, but a fainted slot is the more
	-- honest answer when it isn't.)
	local function findRunEndMon()
		local found
		pcall(function()
			for slot = 1, 6 do
				local m = TrackerAPI.getPlayerPokemon(slot)
				if m and (m.pokemonID or 0) ~= 0 and (m.curHP or 1) == 0 then
					found = m
					break
				end
			end
			if not found then found = TrackerAPI.getPlayerPokemon(1) end
		end)
		if found and (found.pokemonID or 0) ~= 0 then return found end
		return nil
	end

	-- How many gym badges the run had earned. Used by the "past Brock" filter and stored on
	-- each record so the filter still works for runs recorded earlier.
	local function countBadges()
		local badges = 0
		pcall(function()
			for _, b in ipairs(TrackerAPI.getBadgeList() or {}) do
				if b == true or b == 1 then badges = badges + 1 end
			end
		end)
		return badges
	end

	-- Species name, nickname and level of the Pokemon the run ended with.
	local function describeRun()
		local mon = findRunEndMon()
		if not mon then return "", "", 0 end
		local species = ""
		pcall(function()
			local info = TrackerAPI.getPokemonInfo(mon.pokemonID)
			if info and info.name then species = info.name end
		end)
		local nick = tostring(mon.nickname or "")
		-- FRLG names un-nicknamed mons after their species (in caps), so only treat it as a
		-- real nickname when it actually differs -- otherwise the panel reads "BULBASAUR (BULBASAUR)".
		if species ~= "" and nick:upper() == species:upper() then nick = "" end
		return species, nick, tonumber(mon.level) or 0
	end

	local function recordRunEnd()
		if runRecorded or not lastPos then return end
		runRecorded = true   -- set even when skipping, so we don't retry every frame
		local badges = countBadges()
		-- Ignored runs are dropped entirely -- not written to history, and not eligible to
		-- become the personal best. "Ignore" means the run never happened as far as we care.
		if Settings.ignoreLabDeaths and lastPos.map == LAB_MAP_ID then return end
		if Settings.requireBadge and badges < 1 then return end

		local species, nick, lvl = describeRun()
		local record = {
			map = lastPos.map, x = lastPos.x, y = lastPos.y,
			when = os.date("%Y-%m-%d %H:%M"),
			mon = species, nick = nick, lvl = lvl, badges = badges,
		}
		table.insert(puddles, 1, record)   -- newest first

		-- Personal best = highest level reached. Kept outside the rolling list so it survives
		-- however many runs come after it. Strictly greater, so the first run to reach a level
		-- keeps the honour rather than being replaced by a later tie.
		if pbPuddle == nil or lvl > (pbPuddle.lvl or 0) then
			pbPuddle = {}
			for k, v in pairs(record) do pbPuddle[k] = v end
		end
		saveHistory()
		invalidateVisible()
	end

	----------------------------------------------------------------------------
	-- Drawing
	----------------------------------------------------------------------------
	-- Filters that hide records already in history from before an option was switched on.
	-- New runs matching these are never recorded at all (see recordRunEnd).
	local function isFiltered(p)
		if Settings.ignoreLabDeaths and p.map == LAB_MAP_ID then return true end
		if Settings.requireBadge and (p.badges or 0) < 1 then return true end
		return false
	end

	-- Two records are "the same run" if they share a tile and timestamp -- used so the PB
	-- isn't drawn twice when it's also one of the recent N.
	local function sameRun(a, b)
		return a and b and a.when == b.when and a.map == b.map and a.x == b.x and a.y == b.y
	end

	-- The personal best (if enabled and not filtered out) plus the most recent N. Filters are
	-- applied BEFORE taking N, so hiding a category gets you N other puddles rather than
	-- N-minus-the-hidden-ones. The PB is extra: it does not consume one of the N.
	local function buildVisiblePuddles()
		local out = {}
		local pb = nil
		if Settings.showPB and pbPuddle and not isFiltered(pbPuddle) then
			pb = {}
			for k, v in pairs(pbPuddle) do pb[k] = v end
			pb.isPB = true
			out[1] = pb
		end
		local limit = math.max(SHOW_MIN, math.min(Settings.maxShown, HISTORY_KEEP))
		local taken = 0
		for _, p in ipairs(puddles) do
			if taken >= limit then break end
			if not isFiltered(p) then
				taken = taken + 1
				if not sameRun(p, pb) then   -- already drawn as the PB
					out[#out + 1] = p
				end
			end
		end
		return out
	end

	-- This list only changes when a run ends, when history is cleared, or when a setting is
	-- saved -- but it gets read every frame, twice (once to pace redraws, once to draw).
	-- Rebuilding it each time allocated a table plus a full copy of the PB record 60 times a
	-- second purely for the garbage collector to eat, so cache it and invalidate on those few
	-- events instead. Callers must treat the returned list as read-only.
	local function visiblePuddles()
		if visibleCache == nil then visibleCache = buildVisiblePuddles() end
		return visibleCache
	end

	-- Screen position of a puddle, using the calibration updateCamera() refreshed this frame.
	-- Only meaningful while `calibrated`.
	local function screenPos(p)
		local cx = Constants.SCREEN.WIDTH / 2 - 8
		local cy = Constants.SCREEN.HEIGHT / 2 - 8
		return math.floor(cx + (p.x - pxStill) * 16 + (scoxNow - scoxStill)),
			math.floor(cy + (p.y - pyStill) * 16 + (scoyNow - scoyStill))
	end

	local function onScreen(sx, sy)
		return sx > -OFFSCREEN_PAD and sx < Constants.SCREEN.WIDTH
			and sy > -OFFSCREEN_PAD and sy < Constants.SCREEN.HEIGHT + OFFSCREEN_PAD
	end

	-- One line per run: "Bulbasaur (Sprout) Lv23", prefixed "PB - " for the personal best.
	-- The nickname only shows when the player actually renamed the mon, and old v1.0 records
	-- fall back to their saved label.
	local function puddleText(p)
		local text
		if (p.mon or "") == "" then
			text = (p.label ~= nil and p.label ~= "") and p.label or "Run ended"
		else
			text = p.mon
			if (p.nick or "") ~= "" then text = text .. " (" .. p.nick .. ")" end
			if (p.lvl or 0) > 0 then text = text .. " Lv" .. tostring(p.lvl) end
		end
		if p.isPB then text = "PB - " .. text end
		return text
	end

	local function drawInfo(list)
		local n = #list
		local pages = math.ceil(n / INFO_MAX)
		local page = (pages > 1) and (math.floor(frame / CYCLE_FRAMES) % pages) or 0
		local first = page * INFO_MAX + 1
		local last = math.min(first + INFO_MAX - 1, n)

		local lines = {}
		local header
		if n == 1 then
			header = "Your run ended here:"
		elseif pages > 1 then
			header = string.format("%d runs ended here (%d-%d):", n, first, last)
		else
			header = n .. " runs ended here:"
		end
		lines[#lines + 1] = { text = header, color = 0xFFFF6666 }
		for i = first, last do
			lines[#lines + 1] = { text = puddleText(list[i]), color = 0xFFFFFFFF }
		end

		local maxChars = 0
		for _, ln in ipairs(lines) do
			if #ln.text > maxChars then maxChars = #ln.text end
		end
		local bx, by = 3, 12
		gui.drawRectangle(bx, by, maxChars * 5 + 9, #lines * 10 + 4, 0xFF000000, 0xC0000000)
		for i, ln in ipairs(lines) do
			Drawing.drawText(bx + 3, by + 2 + (i - 1) * 10, ln.text,
				withAlpha(ln.color, 255), withAlpha(0x000000, 210))
		end
	end

	local function draw()
		if Battle ~= nil and Battle.inBattleScreen then return end
		-- The camera reference is maintained per frame by updateCamera(); if it hasn't managed a
		-- clean read yet there is nothing sane to position against.
		if not calibrated then return end
		local list = visiblePuddles()
		if #list == 0 then return end

		local myMap = TrackerAPI.getMapId() or 0
		local myX = Memory.readword(OBJEVENTS + 0x10)
		local myY = Memory.readword(OBJEVENTS + 0x12)
		local near = nil

		for _, p in ipairs(list) do
			if p.map == myMap then
				local sx, sy = screenPos(p)
				if onScreen(sx, sy) then
					-- two stacked ellipses give a soft-edged splat without needing an image;
					-- the personal best is gold so you can pick it out without walking onto it
					local fill = p.isPB and PB_FILL or PUDDLE_FILL
					gui.drawEllipse(sx, sy + 8, 15, 8,
						withAlpha(fill, PUDDLE_EDGE_A), withAlpha(fill, PUDDLE_FILL_A))
					gui.drawEllipse(sx + 3, sy + 10, 9, 4,
						withAlpha(fill, 0), withAlpha(fill, PUDDLE_FILL_A))
				end
				if math.max(math.abs(p.x - myX), math.abs(p.y - myY)) <= PUDDLE_NEAR then
					near = near or {}
					table.insert(near, p)
				end
			end
		end
		if near and Settings.showInfoPanel then drawInfo(near) end
	end

	----------------------------------------------------------------------------
	-- Per-frame work
	----------------------------------------------------------------------------
	-- Refresh the camera reference: recalibrate against a "still" snapshot whenever the camera
	-- isn't moving, then offset by live scroll while it is. Without this the puddles jump a
	-- whole tile at a time and visibly lag the map as you walk.
	--
	-- This used to live in draw(), where it only ran on actual redraws -- so at the idle 2Hz
	-- cadence it was comparing camera positions 30 frames apart and calling that "still".
	-- Running it per frame makes both the still-detection and the scroll test honest, and lets
	-- the redraw pacing below reuse the same numbers.
	local function updateCamera()
		local sx, sy = readS16(SCO_X), readS16(SCO_Y)
		if sx == nil or sy == nil then
			calibrated, isScrolling = false, false
			return false
		end
		isScrolling = (prevScox ~= nil) and (sx ~= prevScox or sy ~= prevScoy)
		prevScox, prevScoy = sx, sy
		scoxNow, scoyNow = sx, sy
		if not calibrated or not isScrolling then
			local okX, px = pcall(Memory.readword, OBJEVENTS + 0x10)
			local okY, py = pcall(Memory.readword, OBJEVENTS + 0x12)
			if okX and okY and px and py then
				pxStill, pyStill = px, py
				scoxStill, scoyStill = sx, sy
				calibrated = true
			end
		end
		return calibrated
	end

	-- True when at least one visible puddle would actually land on screen this frame. Sharing a
	-- map isn't enough: standing in a corner of Oak's Lab with every puddle off camera used to
	-- pin the Tracker at 60Hz to draw precisely nothing.
	local function anyPuddleOnScreen(list)
		local myMap = TrackerAPI.getMapId() or 0
		for _, p in ipairs(list) do
			if p.map == myMap then
				local sx, sy = screenPos(p)
				if onScreen(sx, sy) then return true end
			end
		end
		return false
	end

	local function frameUpdate()
		frame = frame + 1

		if runIsOver() then
			recordRunEnd()
		else
			trackPosition()
			runRecorded = false        -- a new run has begun; arm the recorder again
		end

		-- Keep the camera reference current every frame, whether or not we end up redrawing.
		if not updateCamera() then return end

		-- Puddle positions are derived from the live camera offset, so at the Tracker's idle
		-- ~2Hz redraw they lag the scrolling map. Forcing a redraw fixes that, but a forced
		-- redraw repaints the ENTIRE Tracker (see PERF_MODES), so buy the smoothness in the
		-- smallest affordable amount: only while the world is actually scrolling, only when a
		-- puddle is genuinely on screen, and at most once every `divisor` frames.
		local divisor = (PERF_MODES[Settings.perfMode] or PERF_MODES[Defaults.perfMode]).divisor
		if divisor == 0 then return end   -- "Off": never force a redraw, whatever else is true
		if not (Program and Program.Frames) then return end

		local list = visiblePuddles()
		if #list == 0 then return end

		-- The info panel pages on a timer, so it needs the occasional redraw even standing still.
		local panelTick = Settings.showInfoPanel and (frame % CYCLE_FRAMES) <= 1
		if not panelTick then
			if not isScrolling then return end
			if (frame % divisor) ~= 0 then return end
		end

		if anyPuddleOnScreen(list) then
			Program.Frames.waitToDraw = 0
		end
	end

	----------------------------------------------------------------------------
	-- Options UI
	----------------------------------------------------------------------------
	local function closeOptionsForm()
		if optionsForm ~= nil then
			pcall(forms.destroy, optionsForm)
			optionsForm = nil
		end
	end

	function self.configureOptions()
		if not Main.IsOnBizhawk() then return end
		closeOptionsForm()
		optionsForm = forms.newform(430, 385, "Lab Puddles Options", function() optionsForm = nil end)

		forms.label(optionsForm, "Puddles to show (most recent run-ends):", 12, 16, 250, 20)
		local countBox = forms.textbox(optionsForm, tostring(Settings.maxShown), 50, 20, nil, 280, 14)
		forms.label(optionsForm, string.format("Range %d-%d. 0 hides them all.", SHOW_MIN, SHOW_MAX),
			12, 42, 340, 20)

		local infoBox = forms.checkbox(optionsForm, "Show run details when standing on a puddle", 12, 70)
		forms.setproperty(infoBox, "AutoSize", true)
		forms.setproperty(infoBox, "Checked", Settings.showInfoPanel == true)

		local pbBox = forms.checkbox(optionsForm, "Always show your personal best, in gold (extra puddle)", 12, 96)
		forms.setproperty(pbBox, "AutoSize", true)
		forms.setproperty(pbBox, "Checked", Settings.showPB == true)

		local labBox = forms.checkbox(optionsForm, "Ignore runs lost in Oak's Lab (not tracked or shown)", 12, 122)
		forms.setproperty(labBox, "AutoSize", true)
		forms.setproperty(labBox, "Checked", Settings.ignoreLabDeaths == true)

		local badgeBox = forms.checkbox(optionsForm, "Only count runs that got past Brock (1+ badge)", 12, 148)
		forms.setproperty(badgeBox, "AutoSize", true)
		forms.setproperty(badgeBox, "Checked", Settings.requireBadge == true)

		-- Smoothness is bought with CPU: every forced redraw repaints the whole Tracker, so this
		-- is the knob that decides whether the extension is nearly free or expensive on an older
		-- machine. Anyone whose emulator drops below 60fps while walking wants "Off" here.
		forms.label(optionsForm, "Puddle smoothness while walking (lower = faster):", 12, 178, 320, 20)
		local perfItems = {}
		for i, key in ipairs(PERF_ORDER) do perfItems[i] = PERF_MODES[key].label end
		local perfDrop = forms.dropdown(optionsForm, { ["Init"] = "..." }, 12, 198, 380, 22)
		pcall(forms.setdropdownitems, perfDrop, perfItems, false)   -- false = keep our order
		pcall(forms.settext, perfDrop,
			(PERF_MODES[Settings.perfMode] or PERF_MODES[Defaults.perfMode]).label)

		local labCount = 0
		for _, p in ipairs(puddles) do
			if p.map == LAB_MAP_ID then labCount = labCount + 1 end
		end
		local pbText = "no personal best yet"
		if pbPuddle then
			pbText = "PB " .. puddleText(pbPuddle)
		end
		local statusLabel = forms.label(optionsForm,
			string.format("%d run-end%s recorded (%d in the lab) - %s.",
				#puddles, #puddles == 1 and "" or "s", labCount, pbText), 12, 232, 380, 20)

		forms.button(optionsForm, "Clear history", function()
			puddles = {}
			pbPuddle = nil
			saveHistory()
			invalidateVisible()
			pcall(forms.settext, statusLabel, "History and personal best cleared.")
			pcall(Program.redraw, true)
		end, 12, 262, 110, 26)

		forms.button(optionsForm, "Save", function()
			local n = tonumber(forms.gettext(countBox))
			if n then
				Settings.maxShown = math.max(SHOW_MIN, math.min(SHOW_MAX, math.floor(n)))
			end
			Settings.showInfoPanel = forms.ischecked(infoBox)
			Settings.showPB = forms.ischecked(pbBox)
			Settings.ignoreLabDeaths = forms.ischecked(labBox)
			Settings.requireBadge = forms.ischecked(badgeBox)
			-- The dropdown hands back its label, so map it back to the key. An unrecognised
			-- label (a failed setdropdownitems leaves "Init") just keeps the current mode.
			local perfKey = PERF_BY_LABEL[tostring(forms.gettext(perfDrop) or "")]
			if perfKey then Settings.perfMode = perfKey end
			saveSettings()
			invalidateVisible()   -- the filters above change which puddles are visible
			closeOptionsForm()
			pcall(Program.redraw, true)
		end, 150, 262, 80, 26)

		forms.button(optionsForm, "Defaults", function()
			pcall(forms.settext, countBox, tostring(Defaults.maxShown))
			pcall(forms.setproperty, infoBox, "Checked", Defaults.showInfoPanel)
			pcall(forms.setproperty, pbBox, "Checked", Defaults.showPB)
			pcall(forms.setproperty, badgeBox, "Checked", Defaults.requireBadge)
			pcall(forms.setproperty, labBox, "Checked", Defaults.ignoreLabDeaths)
			pcall(forms.settext, perfDrop, PERF_MODES[Defaults.perfMode].label)
		end, 238, 262, 80, 26)

		forms.button(optionsForm, "Cancel", function() closeOptionsForm() end, 326, 262, 60, 26)
	end

	----------------------------------------------------------------------------
	-- Auto-update
	----------------------------------------------------------------------------
	-- Clicking "Check for Updates" compares this file's self.version against the newest
	-- GitHub release tag (e.g. "v1.1" -> "1.1"), so remember to bump self.version and tag
	-- the release to match, or the Tracker will never see the update.
	function self.checkForUpdates()
		local versionCheckUrl = string.format("https://api.github.com/repos/%s/releases/latest", self.github)
		local versionResponsePattern = '"tag_name":%s+"%w*(%d+%.%d+)"' -- matches "1.1" in "tag_name": "v1.1"
		local downloadUrl = string.format("%s/releases/latest", self.url)
		-- true when the installed version is OLDER than the one online
		local compareFunc = function(a, b) return a ~= b and not Utils.isNewerVersion(a, b) end
		local isUpdateAvailable = Utils.checkForVersionUpdate(versionCheckUrl, self.version,
			versionResponsePattern, compareFunc)
		return isUpdateAvailable, downloadUrl
	end

	-- Overrides the Tracker's default install purely to protect the player's data: an update
	-- downloads the repo and copies it over the extensions folder, so if history.json or
	-- settings.json ever get committed to the repo by mistake they would overwrite the
	-- player's real puddle history. Excluding them by name makes that impossible.
	function self.downloadAndInstallUpdate()
		return TrackerAPI.updateExtension(EXT_KEY, nil, {
			'.editorconfig', '.gitattributes', '.gitignore', 'README.md', 'LICENSE',
			HISTORY_FILE, SETTINGS_FILE,
		})
	end

	----------------------------------------------------------------------------
	-- Tracker hooks
	----------------------------------------------------------------------------
	function self.startup()
		if not ensureFolder() then
			-- Not fatal: the overlay still runs, it just can't remember anything. Say so in
			-- the Lua console rather than failing silently and looking like a lost history.
			print("[Lab Puddles] Could not create or access the data folder; run history will not be saved.")
		end
		pcall(loadSettings)
		pcall(loadHistory)
	end

	function self.unload()
		closeOptionsForm()
	end

	-- Executed once every 30 frames or after any redraw event is scheduled
	function self.afterRedraw()
		if not Main.IsOnBizhawk() then return end
		pcall(draw)
	end

	-- [Bizhawk only] Executed each frame
	function self.inputCheckBizhawk()
		pcall(frameUpdate)
	end

	return self
end
return LabPuddles
