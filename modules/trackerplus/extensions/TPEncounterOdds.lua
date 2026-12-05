-- Encounter Odds: an Ironmon Tracker extension (part of Ironmon Launcher's Tracker Plus set).
-- Counts the wild Pokemon you actually meet on each route of this seed (walking, surfing, each rod, rock
-- smash) and turns the counts into odds: how often each species has shown up there, and how likely the next
-- encounter is to be a species you haven't met on that route yet. The route you're on shows in the tracker's
-- rotating info box; every area of it is on its own screen (Settings > Extensions > Encounter Odds > Options).
-- Counts are saved next to the extension (TPEncounterOdds.txt, tab-separated) per seed, so they survive restarts.
--
-- Ironmon-fair: it only counts encounters you've had. It never reads the seed's encounter tables, and the
-- only game fact it uses is how many encounter slots each kind of area has (12 walking, 5 surfing...), which
-- is the same in every seed. "New species" odds are the Good-Turing estimate: the share of encounters here
-- that were a species seen only once.
-- Pure Lua on the Tracker's own API; no other files or libraries.

local function TPEncounterOdds()
	local self = {}
	self.version = "1.0"
	self.name = "Encounter Odds"
	self.author = "Ironmon Launcher"
	self.description = "Counts the wild Pokemon you meet on each route of this seed and shows the odds of each, plus the chance the next one is new. Uses only encounters you've had."
	self.requiredExtKeys = {}

	local FILE = "TPEncounterOdds.txt"
	-- encounter slots per area in Gen 3 (pret: wild_encounters.json); a seed can repeat a species across slots
	self.SLOTS = { ["Walking"] = 12, ["Surfing"] = 5, ["Underwater"] = 5, ["RockSmash"] = 5,
		["Old Rod"] = 2, ["Good Rod"] = 3, ["Super Rod"] = 5 }
	local AREA_NAMES = { ["RockSmash"] = "Rock Smash" }

	local data = { id = "", maps = {} } -- maps[mapId][area][pokemonID] = count
	local counted = {}                  -- personalities already counted (one wild Pokemon = one encounter)
	local carouselIndex = nil

	---------------------------------------------------------------- pure logic (tested outside the Tracker)

	function self.record(d, mapId, area, pokemonID)
		d.maps[mapId] = d.maps[mapId] or {}
		local a = d.maps[mapId][area] or {}
		d.maps[mapId][area] = a
		a[pokemonID] = (a[pokemonID] or 0) + 1
		return a[pokemonID]
	end

	-- { total, rows = { {id, n, pct} sorted most first }, newPct (nil with no encounters), unseenMax (or nil) }
	function self.odds(counts, slots)
		local rows, total, singles = {}, 0, 0
		for id, n in pairs(counts or {}) do
			table.insert(rows, { id = id, n = n })
			total = total + n
			if n == 1 then singles = singles + 1 end
		end
		table.sort(rows, function(a, b) if a.n ~= b.n then return a.n > b.n end return a.id < b.id end)
		for _, r in ipairs(rows) do r.pct = math.floor(100 * r.n / total + 0.5) end
		local out = { total = total, rows = rows }
		if total > 0 then out.newPct = math.floor(100 * singles / total + 0.5) end
		if slots then out.unseenMax = math.max(0, slots - #rows) end
		return out
	end

	-- The areas of one map, most encounters first: { {area, odds} }
	function self.areas(d, mapId)
		local out = {}
		for area, counts in pairs(d.maps[mapId] or {}) do
			table.insert(out, { area = area, odds = self.odds(counts, self.SLOTS[area]) })
		end
		table.sort(out, function(a, b) if a.odds.total ~= b.odds.total then return a.odds.total > b.odds.total end return a.area < b.area end)
		return out
	end

	function self.areaName(area)
		return AREA_NAMES[area] or area
	end

	function self.fit(text, n)
		text = tostring(text or "")
		if #text <= n then return text end
		return text:sub(1, n - 1) .. "."
	end

	-- Two info-box lines for the busiest area of a map; nameOf(id) -> species name
	function self.boxLines(d, mapId, mapName, nameOf, width)
		width = width or 34
		local areas = self.areas(d, mapId)
		local top = areas[1]
		if not top then return nil end
		local o = top.odds
		local head = string.format("%s %s: %d met", mapName or "Here", self.areaName(top.area), o.total)
		local parts = {}
		for i = 1, math.min(3, #o.rows) do
			table.insert(parts, string.format("%s %d%%", nameOf(o.rows[i].id), o.rows[i].pct))
		end
		local line2 = table.concat(parts, " ")
		if #line2 > width or #o.rows > 3 then
			-- keep whole entries; say how many didn't fit
			local kept, used = {}, 0
			for i, p in ipairs(parts) do
				local more = #o.rows - i
				local tail = more > 0 and string.format(" +%d", more) or ""
				if used + #p + (i > 1 and 1 or 0) + #tail > width and i > 1 then break end
				table.insert(kept, p)
				used = used + #p + (i > 1 and 1 or 0)
			end
			local more = #o.rows - #kept
			line2 = table.concat(kept, " ") .. (more > 0 and string.format(" +%d", more) or "")
		end
		return { self.fit(head, width), self.fit(line2, width) }
	end

	function self.serialize(d)
		local lines = { "run\t" .. (d.id or "") }
		local maps = {}
		for mapId in pairs(d.maps) do table.insert(maps, mapId) end
		table.sort(maps)
		for _, mapId in ipairs(maps) do
			local areas = {}
			for area in pairs(d.maps[mapId]) do table.insert(areas, area) end
			table.sort(areas)
			for _, area in ipairs(areas) do
				local ids = {}
				for id in pairs(d.maps[mapId][area]) do table.insert(ids, id) end
				table.sort(ids)
				for _, id in ipairs(ids) do
					table.insert(lines, string.format("%d\t%s\t%d\t%d", mapId, area, id, d.maps[mapId][area][id]))
				end
			end
		end
		return table.concat(lines, "\n") .. "\n"
	end

	function self.parse(text)
		local d = { id = "", maps = {} }
		for line in tostring(text or ""):gmatch("[^\r\n]+") do
			local id = line:match("^run\t(.*)$")
			if id then
				d.id = id
			else
				local m, area, pid, n = line:match("^(%d+)\t([^\t]+)\t(%d+)\t(%d+)$")
				if m then
					m, pid = tonumber(m), tonumber(pid)
					d.maps[m] = d.maps[m] or {}
					d.maps[m][area] = d.maps[m][area] or {}
					d.maps[m][area][pid] = tonumber(n)
				end
			end
		end
		return d
	end

	-- for tests
	self._data = function() return data end

	---------------------------------------------------------------- tracker glue

	local function filePath(name)
		return FileManager.prependDir(FileManager.Folders.Custom .. FileManager.slash .. name)
	end

	local function readFile(path)
		local f = io.open(path, "r")
		if not f then return nil end
		local text = f:read("*a")
		f:close()
		return text
	end

	local function save()
		local f = io.open(filePath(FILE), "w")
		if not f then return end
		f:write(self.serialize(data))
		f:close()
	end

	local function currentRunId()
		local d = Tracker.Data or {}
		if (d.trainerID or 0) == 0 then return nil end
		return string.format("%s-%s", tostring(d.romHash or ""), tostring(d.trainerID))
	end

	local function nameOf(id)
		local mon = PokemonData.Pokemon[id]
		return mon and mon.name or ("#" .. tostring(id))
	end

	local function mapName(mapId)
		local info = type(RouteData) == "table" and type(RouteData.Info) == "table" and RouteData.Info[mapId]
		return (type(info) == "table" and info.name) or ("Map " .. tostring(mapId))
	end

	local function startRunIfNew()
		local id = currentRunId()
		if not id or id == data.id then return end
		data = { id = id, maps = {} }
		counted = {}
		save()
	end

	-- One wild Pokemon, counted once, after the Tracker has worked out where it came from (walking, a rod...)
	function self.checkEncounter()
		if not Battle.inActiveBattle() or not Battle.isWildEncounter then return false end
		local slot = Battle.Combatants and Battle.Combatants.LeftOther or 1
		local enemy = Tracker.getPokemon(slot, false)
		if not enemy or (enemy.personality or 0) == 0 or not PokemonData.isValid(enemy.pokemonID) then return false end
		if counted[enemy.personality] then return false end
		local parties = Battle.BattleParties and Battle.BattleParties[1]
		local battler = parties and parties[slot]
		if battler and not battler.seenAlready then return false end -- the Tracker hasn't placed it yet
		local route = Battle.CurrentRoute or {}
		local area = route.encounterArea
		if not area or area == "Trainer" or area == "Static" or route.hasInfo == false then return false end
		counted[enemy.personality] = true
		self.record(data, TrackerAPI.getMapId(), area, enemy.pokemonID)
		save()
		return true
	end

	function self.afterProgramDataUpdate()
		if not TrackerAPI.hasGameStarted() then return end
		startRunIfNew()
		if data.id == "" then return end
		self.checkEncounter()
	end

	---------------------------------------------------------------- info box slot

	local function isOurs()
		return carouselIndex ~= nil and TrackerScreen.carouselIndex == carouselIndex and Program.currentScreen == TrackerScreen
	end

	function self.getLines()
		local mapId = TrackerAPI.getMapId()
		return self.boxLines(data, mapId, mapName(mapId), nameOf, 34)
	end

	function self.afterRedraw()
		if not isOurs() then return end
		local lines = self.getLines()
		if not lines then return end
		local x = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN + 1
		local shadow = Utils.calcShadowColor(Theme.COLORS["Lower box background"])
		Drawing.drawText(x, 136, lines[1], Theme.COLORS["Lower box text"], shadow)
		Drawing.drawText(x, 145, lines[2], Theme.COLORS["Lower box text"], shadow)
	end

	---------------------------------------------------------------- full screen: every area of this map

	local Screen = { Buttons = {} }

	function Screen.refreshButtons() end

	function Screen.checkInput(xmouse, ymouse)
		Input.checkButtonsClicked(xmouse, ymouse, Screen.Buttons)
	end

	-- The screen's text rows for a map: { {text, kind} } with kind "head", "row" or "note"
	function self.screenRows(d, mapId, nameFn)
		local rows = {}
		for _, a in ipairs(self.areas(d, mapId)) do
			local o = a.odds
			table.insert(rows, { text = string.format("%s: %d met", self.areaName(a.area), o.total), kind = "head" })
			for _, r in ipairs(o.rows) do
				table.insert(rows, { text = self.fit(nameFn(r.id), 14), n = r.n, pct = r.pct, kind = "row" })
			end
			local note = string.format("Next is new: ~%d%%", o.newPct or 100)
			if o.unseenMax and o.unseenMax > 0 then note = note .. string.format(", up to %d more", o.unseenMax) end
			table.insert(rows, { text = note, kind = "note" })
		end
		return rows
	end

	function Screen.drawScreen()
		Drawing.drawBackgroundAndMargins()
		local fill = Theme.COLORS["Lower box background"]
		gui.defaultTextBackground(fill)
		local shadow = Utils.calcShadowColor(fill)
		local x = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN
		local y = Constants.SCREEN.MARGIN + 10
		local w = Constants.SCREEN.RIGHT_GAP - (Constants.SCREEN.MARGIN * 2)
		local h = Constants.SCREEN.HEIGHT - (Constants.SCREEN.MARGIN * 2) - 10
		local mapId = TrackerAPI.getMapId()
		Drawing.drawText(x, Constants.SCREEN.MARGIN - 2, self.fit("ODDS: " .. mapName(mapId):upper(), 26), Theme.COLORS["Header text"], Utils.calcShadowColor(Theme.COLORS["Main background"]))
		gui.drawRectangle(x, y, w, h, Theme.COLORS["Lower box border"], fill)
		local rows = self.screenRows(data, mapId, nameOf)
		if #rows == 0 then
			Drawing.drawText(x + 3, y + 3, "No wild encounters here yet.", Theme.COLORS["Lower box text"], shadow)
		end
		local lineY = y + 2
		for i, r in ipairs(rows) do
			if i > 12 then break end
			local color = Theme.COLORS["Lower box text"]
			if r.kind == "head" then color = Theme.COLORS["Intermediate text"] end
			if r.kind == "note" then color = Theme.COLORS["Positive text"] end
			if r.kind == "row" then
				Drawing.drawText(x + 6, lineY, r.text, color, shadow)
				Drawing.drawText(x + 80, lineY, tostring(r.n), color, shadow)
				Drawing.drawText(x + 104, lineY, string.format("%d%%", r.pct), color, shadow)
			else
				Drawing.drawText(x + 2, lineY, self.fit(r.text, 26), color, shadow)
			end
			lineY = lineY + 11
		end
		for _, button in pairs(Screen.Buttons) do
			Drawing.drawButton(button, shadow)
		end
	end

	function self.configureOptions()
		Program.changeScreenView(Screen)
	end

	---------------------------------------------------------------- lifecycle

	function self.startup()
		local text = readFile(filePath(FILE))
		if text then data = self.parse(text) end
		Screen.Buttons.Back = Drawing.createUIElementBackButton(function() Program.changeScreenView(TrackerScreen) end)
		local items = TrackerScreen.CarouselItems
		carouselIndex = #items + 1
		items[carouselIndex] = {
			type = carouselIndex,
			framesToShow = 180,
			canShow = function()
				if not Main.IsOnBizhawk() then return false end
				if Battle.inActiveBattle() and not Battle.isWildEncounter then return false end
				return self.getLines() ~= nil
			end,
			getContentList = function() return {} end,
		}
	end

	function self.unload()
		if Program.currentScreen == Screen then Program.changeScreenView(TrackerScreen) end
		if not carouselIndex then return end
		local items = TrackerScreen.CarouselItems
		if carouselIndex == #items then
			items[carouselIndex] = nil
		else
			items[carouselIndex] = { type = carouselIndex, framesToShow = 0, canShow = function() return false end,
				getContentList = function() return {} end }
		end
		if TrackerScreen.carouselIndex == carouselIndex then TrackerScreen.carouselIndex = 1 end
		carouselIndex = nil
	end

	return self
end
return TPEncounterOdds
