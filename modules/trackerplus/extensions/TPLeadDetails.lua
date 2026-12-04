-- Lead Details: an Ironmon Tracker extension (part of Ironmon Launcher's Tracker Plus set).
-- More about the Pokemon you're looking at, without clicking anything:
--   * a slot in the tracker's rotating info box (in and out of battle) that flips between
--       "Adamant: +Atk -SpA" / "Intimidate: foe Atk -1 on entry"   (nature and what the ability does)
--       "Lv 18: 342 exp to Lv 19 (68%)" / "Evolves Lv 20, move Lv 21"   (left out when Level Planner is on, as it
--       shows the same in its own slot)
--   * the first time it runs it turns on two Tracker options that are off out of the box: the exp bar under the
--     level, and stat numbers coloured by nature. Change them back in the Tracker's settings any time; this
--     extension won't turn them on again.
--
-- Ironmon-fair: only your own Pokemon, and only what the in-game summary shows (nature, ability, exp) or the
-- Tracker already shows (evolution and move levels). It never names an upcoming move.
-- Pure Lua on the Tracker's own API; no other files or libraries.

local function TPLeadDetails()
	local self = {}
	self.version = "1.1"
	self.name = "Lead Details"
	self.author = "Ironmon Launcher"
	self.description = "Shows your Pokemon's nature (+/- stats), what its ability does, exp to the next level and its evolution and next move level in the tracker's info box, and turns on the exp bar and nature-coloured stats."
	self.requiredExtKeys = {}

	local carouselIndex = nil
	self.SECONDS_PER_PAGE = 4
	self.now = os.time

	---------------------------------------------------------------- data

	-- Gen 3 natures in game order: index n raises STATS[floor(n / 5) + 1] and lowers STATS[n % 5 + 1] (equal: neutral)
	self.NATURES = { "Hardy", "Lonely", "Brave", "Adamant", "Naughty", "Bold", "Docile", "Relaxed", "Impish", "Lax",
		"Timid", "Hasty", "Serious", "Jolly", "Naive", "Modest", "Mild", "Quiet", "Bashful", "Rash", "Calm", "Gentle",
		"Sassy", "Careful", "Quirky" }
	self.STATS = { "Atk", "Def", "Spe", "SpA", "SpD" }

	-- What each Gen 3 ability does in battle, short enough for the info box (by ability id)
	self.ABILITY_SHORT = {
		[1] = "no battle effect", [2] = "rain when it enters", [3] = "Spe +1 every turn", [4] = "no critical hits",
		[5] = "immune to OHKO moves", [6] = "stops Explosion", [7] = "can't be paralyzed", [8] = "evasion up in sand",
		[9] = "contact may paralyze", [10] = "Electric heals it", [11] = "Water heals it",
		[12] = "can't be infatuated", [13] = "cancels weather", [14] = "accuracy x1.3", [15] = "can't fall asleep",
		[16] = "becomes hit's type", [17] = "can't be poisoned", [18] = "Fire immune, Fire up",
		[19] = "no added effects", [20] = "can't be confused", [21] = "can't be forced out",
		[22] = "foe Atk -1 on entry", [23] = "foes can't escape", [24] = "contact hurts foe", [25] = "only super-eff. hits",
		[26] = "Ground immune", [27] = "contact: psn/par/slp", [28] = "shares psn/par/brn", [29] = "stats can't drop",
		[30] = "heals status on swap", [31] = "draws Electric moves", [32] = "added effects x2",
		[33] = "Spe x2 in rain", [34] = "Spe x2 in sun", [35] = "no battle effect", [36] = "copies foe ability",
		[37] = "Atk x2", [38] = "contact may poison", [39] = "can't flinch", [40] = "can't be frozen",
		[41] = "can't be burned", [42] = "Steel foes can't flee", [43] = "sound moves miss it", [44] = "heals in rain",
		[45] = "sandstorm on entry", [46] = "foe moves use 2 PP", [47] = "Fire/Ice dmg halved",
		[48] = "wakes up faster", [49] = "contact may burn", [50] = "always flees wilds", [51] = "accuracy can't drop",
		[52] = "Atk can't drop", [53] = "may find items", [54] = "acts every other turn", [55] = "Atk x1.5, less acc.",
		[56] = "contact may infatuate", [57] = "SpA up with Minus", [58] = "SpA up with Plus",
		[59] = "type follows weather", [60] = "item can't be taken", [61] = "may cure status",
		[62] = "Atk x1.5 if statused", [63] = "Def x1.5 if statused", [64] = "drain moves hurt foe",
		[65] = "Grass x1.5 at low HP", [66] = "Fire x1.5 at low HP", [67] = "Water x1.5 at low HP",
		[68] = "Bug x1.5 at low HP", [69] = "no recoil damage", [70] = "sun when it enters", [71] = "foes can't escape",
		[72] = "can't fall asleep", [73] = "stats can't drop", [74] = "Atk x2", [75] = "no critical hits",
		[76] = "sound moves miss it", [77] = "cancels weather",
	}

	---------------------------------------------------------------- pure logic (tested outside the Tracker)

	local function fit(text)
		text = tostring(text or "")
		if #text <= 34 then return text end
		return text:sub(1, 33) .. "."
	end
	self.fit = fit

	-- "Adamant: +Atk -SpA", "Hardy: neutral"; names: the Tracker's (translated) nature names, if it has them
	function self.natureLine(nature, names)
		if type(nature) ~= "number" or nature < 0 or nature > 24 then return nil end
		local name = (names or {})[nature + 1] or self.NATURES[nature + 1]
		local up, down = math.floor(nature / 5) + 1, nature % 5 + 1
		if up == down then return fit(name .. ": neutral") end
		return fit(string.format("%s: +%s -%s", name, self.STATS[up], self.STATS[down]))
	end

	-- "Intimidate: foe Atk -1 on entry"; falls back to the name alone for an ability without a short text
	function self.abilityLine(id, name)
		if not name or name == "" then return nil end
		local short = self.ABILITY_SHORT[id]
		if not short then return fit(name) end
		local line = name .. ": " .. short
		return #line <= 34 and line or fit(short:sub(1, 1):upper() .. short:sub(2))
	end

	function self.evolutionLevel(evo)
		if type(evo) == "number" then return evo end
		if type(evo) ~= "string" then return nil end
		local first = evo:match("^%s*(%d+)")
		return first and tonumber(first) or nil
	end

	function self.evolutionLabel(evo)
		if type(evo) ~= "table" then return nil end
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
		return nil
	end

	-- "Lv 18: 342 exp to Lv 19 (68%)" and "Evolves Lv 20, move Lv 21"
	function self.progressLines(p, evo, moveLevels)
		local level = p.level or 0
		local line1
		if level >= 100 then
			line1 = "Lv 100: max level"
		else
			local cur, total = p.currentExp or 0, p.totalExp or 0
			local pct = total > 0 and math.floor(100 * cur / total) or 0
			line1 = string.format("Lv %d: %d exp to Lv %d (%d%%)", level, math.max(0, total - cur), level + 1, pct)
		end
		local parts = {}
		local evoLv = self.evolutionLevel(evo)
		if evoLv and evoLv > level then
			table.insert(parts, string.format("Evolves Lv %d", evoLv))
		elseif evoLv then
			table.insert(parts, "Can evolve now")
		else
			local label = self.evolutionLabel(evo)
			table.insert(parts, label and ("Evo: " .. label) or "No evolution")
		end
		local nextMove = nil
		for _, lv in ipairs(moveLevels or {}) do
			if type(lv) == "number" and lv > level and (nextMove == nil or lv < nextMove) then nextMove = lv end
		end
		table.insert(parts, nextMove and string.format("move Lv %d", nextMove) or "no more moves")
		return { fit(line1), fit(table.concat(parts, ", ")) }
	end

	-- The pages for one Pokemon. info: {nature, natureNames, abilityId, abilityName, level, currentExp, totalExp,
	-- evo, moveLevels}. Returns a list of {line1, line2}. skipProgress: leave out the exp/evolution page (the Level
	-- Planner extension already shows the same two lines in its own slot).
	function self.pages(info, skipProgress)
		if not info then return { { "Lead Details:", "no Pokemon in your party yet" } } end
		local out = {}
		local n = self.natureLine(info.nature, info.natureNames)
		local a = self.abilityLine(info.abilityId, info.abilityName)
		if n or a then table.insert(out, { n or "", a or "" }) end
		if (info.level or 0) > 0 and not (skipProgress and #out > 0) then
			table.insert(out, self.progressLines(info, info.evo, info.moveLevels))
		end
		if #out == 0 then out = { { "Lead Details:", "nothing to show yet" } } end
		return out
	end

	function self.pageFor(count, seconds)
		if count <= 1 then return 1 end
		return math.floor(seconds / self.SECONDS_PER_PAGE) % count + 1
	end

	---------------------------------------------------------------- tracker glue

	function self.leadInfo()
		local p = Tracker.getPokemon(1, true)
		if not p or not PokemonData.isValid(p.pokemonID) then return nil end
		local mon = PokemonData.Pokemon[p.pokemonID] or {}
		local abilityId = PokemonData.getAbilityId(p.pokemonID, p.abilityNum)
		local ability = AbilityData.Abilities[abilityId]
		local names = ((Resources or {}).Game or {}).NatureNames
		return {
			nature = p.nature, natureNames = names,
			abilityId = abilityId, abilityName = ability and ability.name or nil,
			level = p.level, currentExp = p.currentExp, totalExp = p.totalExp,
			evo = mon.evolution, moveLevels = (mon.movelvls or {})[GameSettings.versiongroup] or {},
		}
	end

	-- True when the Level Planner extension is installed and turned on
	function self.plannerOn()
		local lib = type(CustomCode) == "table" and CustomCode.ExtensionLibrary or nil
		local planner = type(lib) == "table" and lib.TPLevelPlanner or nil
		return type(planner) == "table" and planner.isEnabled == true
	end

	function self.getLines()
		local pages = self.pages(self.leadInfo(), self.plannerOn())
		return pages[self.pageFor(#pages, self.now())]
	end

	-- Turn on the Tracker's own exp bar and nature-coloured stats, once (the player can turn them off again)
	self.BUILT_INS = { "Show experience points bar", "Color stat numbers by nature" }
	function self.enableBuiltIns()
		if TrackerAPI.getExtensionSetting(self.name, "builtInsOn") then return false end
		local changed = false
		for _, key in ipairs(self.BUILT_INS) do
			if Options[key] == false then
				Options[key] = true
				changed = true
			end
		end
		TrackerAPI.saveExtensionSetting(self.name, "builtInsOn", true)
		if changed then Main.SaveSettings(true) end
		return changed
	end

	local function isOurs()
		return carouselIndex ~= nil and TrackerScreen.carouselIndex == carouselIndex and Program.currentScreen == TrackerScreen
	end

	function self.startup()
		pcall(self.enableBuiltIns)
		local items = TrackerScreen.CarouselItems
		carouselIndex = #items + 1
		items[carouselIndex] = {
			type = carouselIndex,
			framesToShow = 480,   -- long enough for both pages
			canShow = function()
				if not Main.IsOnBizhawk() or not TrackerAPI.hasGameStarted() then return false end
				return Battle.isViewingOwn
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
return TPLeadDetails
