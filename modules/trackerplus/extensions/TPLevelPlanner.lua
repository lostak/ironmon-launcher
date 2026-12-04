-- Level Planner: an Ironmon Tracker extension (part of Ironmon Launcher's Tracker Plus set).
-- Adds a slot to the tracker's rotating info box, outside battle, with your lead's progress in one place:
-- exp to the next level, the level it evolves at, and the next level it learns a move.
--
-- Ironmon-fair: everything shown is something the game or the Tracker already shows you: exp to the
-- next level is on the in-game summary, and the evolution and move levels are the ones the Tracker
-- displays. It never names an upcoming move.
-- Pure Lua on the Tracker's own API; no other files or libraries.

local function TPLevelPlanner()
	local self = {}
	self.version = "1.0"
	self.name = "Level Planner"
	self.author = "Ironmon Launcher"
	self.description = "Shows your lead's exp to the next level, the level it evolves at and its next move level, in the tracker's rotating info box outside battle."
	self.requiredExtKeys = {}

	local carouselIndex = nil

	---------------------------------------------------------------- pure logic (tested outside the Tracker)

	-- The evolution level as a number, or nil (stone, friendship, trade, no evolution...)
	function self.evolutionLevel(evo)
		if type(evo) == "number" then return evo end
		if type(evo) ~= "string" then return nil end
		local first = evo:match("^%s*(%d+)") -- "16", or "30/37" for branched evolutions: the first is reached first
		return first and tonumber(first) or nil
	end

	-- A short label for a non-level evolution (e.g. "Friend", "Thunder"), or nil
	function self.evolutionLabel(evo)
		if type(evo) == "table" then
			local short = evo.short or {}
			local usable = #short > 0 and #short <= 2
			for _, s in ipairs(short) do
				if type(s) ~= "string" or s == "" or s == "---" or s:find("%%") then usable = false end
			end
			if usable then return table.concat(short, "/") end
			if short[1] == "---" then return nil end
			if type(evo.abbreviation) == "string" and evo.abbreviation ~= "---" and evo.abbreviation ~= "" then
				return evo.abbreviation:sub(1, 1) .. evo.abbreviation:sub(2):lower()
			end
		end
		return nil
	end

	function self.nextMoveLevel(levels, currentLevel)
		local best = nil
		for _, lv in ipairs(levels or {}) do
			if type(lv) == "number" and lv > currentLevel and (best == nil or lv < best) then best = lv end
		end
		return best
	end

	-- Two display lines for the lead. p: {level, currentExp, totalExp}; evo: PokemonData evolution field;
	-- moveLevels: list of learn levels
	function self.describe(p, evo, moveLevels)
		if not p or (p.level or 0) <= 0 then return { "Level Planner:", "no Pokemon in your party yet" } end
		local line1
		if p.level >= 100 then
			line1 = "Lv 100: max level"
		else
			local toNext = math.max(0, (p.totalExp or 0) - (p.currentExp or 0))
			line1 = string.format("Lv %d: %s exp to Lv %d", p.level, tostring(toNext), p.level + 1)
		end
		local parts = {}
		local evoLv = self.evolutionLevel(evo)
		if evoLv and evoLv > p.level then
			table.insert(parts, string.format("Evolves Lv %d", evoLv))
		elseif evoLv and evoLv <= p.level then
			table.insert(parts, "Can evolve now")
		else
			local label = self.evolutionLabel(evo)
			if label then table.insert(parts, "Evo: " .. label) end
		end
		local mv = self.nextMoveLevel(moveLevels, p.level)
		table.insert(parts, mv and string.format("move Lv %d", mv) or "no more moves")
		local line2 = table.concat(parts, ", ")
		if #line2 > 34 then line2 = table.concat(parts, ",") end
		return { line1, line2 }
	end

	---------------------------------------------------------------- tracker glue

	function self.getLines()
		local p = Tracker.getPokemon(1, true)
		if not p or not PokemonData.isValid(p.pokemonID) then return self.describe(nil) end
		local mon = PokemonData.Pokemon[p.pokemonID] or {}
		local levels = (mon.movelvls or {})[GameSettings.versiongroup] or {}
		return self.describe(p, mon.evolution, levels)
	end

	local function isOurs()
		return carouselIndex ~= nil and TrackerScreen.carouselIndex == carouselIndex and Program.currentScreen == TrackerScreen
	end

	function self.startup()
		local items = TrackerScreen.CarouselItems
		carouselIndex = #items + 1
		items[carouselIndex] = {
			type = carouselIndex,
			framesToShow = 180,
			canShow = function()
				if not Main.IsOnBizhawk() or not TrackerAPI.hasGameStarted() then return false end
				return Battle.isViewingOwn and not Battle.inActiveBattle()
			end,
			getContentList = function() return {} end,
		}
	end

	function self.unload()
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

	function self.afterRedraw()
		if not isOurs() then return end
		local x = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN + 1
		local shadow = Utils.calcShadowColor(Theme.COLORS["Lower box background"])
		local lines = self.getLines()
		Drawing.drawText(x, 136, lines[1] or "", Theme.COLORS["Lower box text"], shadow)
		Drawing.drawText(x, 145, lines[2] or "", Theme.COLORS["Lower box text"], shadow)
	end

	return self
end
return TPLevelPlanner
