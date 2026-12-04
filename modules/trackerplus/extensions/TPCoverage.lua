-- Coverage: an Ironmon Tracker extension (part of Ironmon Launcher's Tracker Plus set).
-- Shows what your lead's damaging moves cover, type by type: which types it hits super effectively, neutrally,
-- only for resisted damage, or can't hit at all, and the best move to use against each type.
--  * A slot in the tracker's rotating info box: a two-line summary ("Coverage: 2x 9, 1x 6, 0.5x 1" /
--    "Can't hit: GHO  Resisted: STE").
--  * A full table (the extension's Options button): all 17 types with the best multiplier and the best move.
-- It complements the Tracker's own Coverage Calculator, which counts Pokemon (dual types included) for move types
-- you pick; this one works per defending type, for your lead's actual moves, always one click away, and names the
-- move to click.
--
-- Ironmon-fair: it uses only your own Pokemon's moves (which the game shows you) and the type chart. It never
-- looks at the enemy. Hidden Power counts only once you have marked its type in the Tracker.
-- Pure Lua on the Tracker's own API; no other files or libraries.

local function TPCoverage()
	local self = {}
	self.version = "1.0"
	self.name = "Coverage"
	self.author = "Ironmon Launcher"
	self.description = "Shows what your lead's moves hit super effectively, neutrally, resisted or not at all, type by type, with the best move for each. Info-box summary plus a full table."
	self.requiredExtKeys = {}

	local carouselIndex = nil

	-- Gen 3 type chart (attacking type -> defending type -> multiplier; missing = 1). The Tracker's own
	-- MoveData.TypeToEffectiveness is used when present; this copy is the fallback and the tests' reference.
	local CHART = {
		normal = { rock = 0.5, ghost = 0, steel = 0.5 },
		fighting = { normal = 2, flying = 0.5, poison = 0.5, rock = 2, bug = 0.5, ghost = 0, steel = 2, psychic = 0.5, ice = 2, dark = 2 },
		flying = { fighting = 2, rock = 0.5, bug = 2, steel = 0.5, grass = 2, electric = 0.5 },
		poison = { poison = 0.5, ground = 0.5, rock = 0.5, ghost = 0.5, steel = 0, grass = 2 },
		ground = { flying = 0, poison = 2, rock = 2, bug = 0.5, steel = 2, fire = 2, grass = 0.5, electric = 2 },
		rock = { fighting = 0.5, flying = 2, ground = 0.5, bug = 2, steel = 0.5, fire = 2, ice = 2 },
		bug = { fighting = 0.5, flying = 0.5, poison = 0.5, ghost = 0.5, steel = 0.5, fire = 0.5, grass = 2, psychic = 2, dark = 2 },
		ghost = { normal = 0, ghost = 2, steel = 0.5, psychic = 2, dark = 0.5 },
		steel = { rock = 2, steel = 0.5, fire = 0.5, water = 0.5, electric = 0.5, ice = 2 },
		fire = { rock = 0.5, bug = 2, steel = 2, fire = 0.5, water = 0.5, grass = 2, ice = 2, dragon = 0.5 },
		water = { ground = 2, rock = 2, fire = 2, water = 0.5, grass = 0.5, dragon = 0.5 },
		grass = { flying = 0.5, poison = 0.5, ground = 2, rock = 2, bug = 0.5, steel = 0.5, fire = 0.5, water = 2, grass = 0.5, dragon = 0.5 },
		electric = { flying = 2, ground = 0, water = 2, grass = 0.5, electric = 0.5, dragon = 0.5 },
		psychic = { fighting = 2, poison = 2, steel = 0.5, psychic = 0.5, dark = 0 },
		ice = { flying = 2, ground = 2, steel = 0.5, fire = 0.5, water = 0.5, grass = 2, ice = 0.5, dragon = 2 },
		dragon = { steel = 0.5, dragon = 2 },
		dark = { fighting = 0.5, ghost = 2, steel = 0.5, psychic = 2, dark = 0.5 },
	}
	self.CHART = CHART
	self.TYPES = { "normal", "fighting", "flying", "poison", "ground", "rock", "bug", "ghost", "steel",
		"fire", "water", "grass", "electric", "psychic", "ice", "dragon", "dark" }
	local ABBR = { normal = "NOR", fighting = "FIG", flying = "FLY", poison = "POI", ground = "GRO", rock = "ROC",
		bug = "BUG", ghost = "GHO", steel = "STE", fire = "FIR", water = "WAT", grass = "GRA", electric = "ELE",
		psychic = "PSY", ice = "ICE", dragon = "DRA", dark = "DAR" }
	self.ABBR = ABBR

	-- Damaging moves whose damage ignores type matchups (fixed damage, OHKO, counters, typeless): the same list
	-- the Tracker's Coverage Calculator leaves out. Hidden Power (237) is handled on its own.
	local NOT_COVERAGE = { [12] = true, [32] = true, [49] = true, [68] = true, [69] = true, [82] = true, [90] = true,
		[101] = true, [117] = true, [149] = true, [162] = true, [165] = true, [243] = true, [248] = true, [251] = true,
		[283] = true, [329] = true, [353] = true }
	local HIDDEN_POWER = 237

	---------------------------------------------------------------- pure logic (tested outside the Tracker)

	function self.multiplier(chart, atk, def)
		local row = chart[atk]
		if not row then return 1 end
		local m = row[def]
		if m == nil then return 1 end
		return m
	end

	-- moves: list of { name, type, power (number or nil when variable) } that count for coverage.
	-- stabTypes: set of the lead's own types. Returns, per defending type, { mult, move } (move = name or nil).
	function self.coverage(moves, stabTypes, chart)
		chart = chart or CHART
		local out = {}
		for _, def in ipairs(self.TYPES) do
			local best = nil
			for _, mv in ipairs(moves) do
				local m = self.multiplier(chart, mv.type, def)
				local score = m * (mv.power or 60) * ((stabTypes or {})[mv.type] and 1.5 or 1)
				if best == nil or m > best.mult or (m == best.mult and score > best.score) then
					best = { mult = m, move = mv.name, score = score }
				end
			end
			out[def] = best and { mult = best.mult, move = best.move } or { mult = nil, move = nil }
		end
		return out
	end

	-- Counts of defending types by best multiplier group, and the types in the two bottom groups
	function self.summarize(cov)
		local s = { super = 0, neutral = 0, resisted = 0, immune = 0, resistedTypes = {}, immuneTypes = {}, any = false }
		for _, def in ipairs(self.TYPES) do
			local c = cov[def]
			if c and c.mult ~= nil then
				s.any = true
				if c.mult >= 2 then s.super = s.super + 1
				elseif c.mult >= 1 then s.neutral = s.neutral + 1
				elseif c.mult > 0 then s.resisted = s.resisted + 1; table.insert(s.resistedTypes, def)
				else s.immune = s.immune + 1; table.insert(s.immuneTypes, def) end
			end
		end
		return s
	end

	local function abbrList(types, max)
		local t = {}
		for i, ty in ipairs(types) do
			if i > max then table.insert(t, "+" .. (#types - max)) break end
			table.insert(t, ABBR[ty] or ty:sub(1, 3):upper())
		end
		return table.concat(t, " ")
	end

	-- The two info-box lines (each at most 34 characters)
	function self.describe(cov)
		local s = self.summarize(cov)
		if not s.any then return { "Coverage:", "no damaging moves yet" } end
		local line1 = string.format("Coverage: 2x %d, 1x %d, 0.5x %d", s.super, s.neutral, s.resisted)
		if s.immune > 0 then line1 = line1 .. string.format(", 0x %d", s.immune) end
		if #line1 > 34 then line1 = string.format("Cov: 2x %d, 1x %d, 0.5x %d, 0x %d", s.super, s.neutral, s.resisted, s.immune) end
		local parts = {}
		if s.immune > 0 then table.insert(parts, "Can't hit: " .. abbrList(s.immuneTypes, 3)) end
		if s.resisted > 0 then
			local room = s.immune > 0 and 2 or 5
			table.insert(parts, (s.immune > 0 and "Res: " or "Resisted: ") .. abbrList(s.resistedTypes, room))
		end
		if #parts == 0 then table.insert(parts, "Hits every type at least 1x") end
		local line2 = table.concat(parts, "  ")
		if #line2 > 34 then line2 = line2:sub(1, 34) end
		return { line1, line2 }
	end

	function self.multText(m)
		if m == nil then return "-" end
		if m == 0 then return "0x" end
		if m == 0.25 then return "1/4x" end
		if m == 0.5 then return "1/2x" end
		if m == math.floor(m) then return string.format("%dx", m) end
		return tostring(m) .. "x"
	end

	---------------------------------------------------------------- tracker glue

	local function chart()
		if MoveData and type(MoveData.TypeToEffectiveness) == "table" and MoveData.TypeToEffectiveness.fire then
			return MoveData.TypeToEffectiveness
		end
		return CHART
	end

	-- The lead's moves that count for coverage, as { name, type, power }
	function self.leadMoves(pokemon)
		local out = {}
		for _, m in ipairs((pokemon or {}).moves or {}) do
			local id = tonumber(m.id) or 0
			local data = MoveData.Moves[id]
			if data and id > 0 then
				local cat = data.category
				local damaging = cat == MoveData.Categories.PHYSICAL or cat == MoveData.Categories.SPECIAL
				if id == HIDDEN_POWER then
					local hp = Tracker.getHiddenPowerType(pokemon)
					if hp and hp ~= MoveData.HIDDEN_POWER_NOT_SET and CHART[hp] then
						table.insert(out, { name = data.name, type = hp, power = nil })
					end
				elseif damaging and not NOT_COVERAGE[id] and CHART[data.type] then
					table.insert(out, { name = data.name, type = data.type, power = tonumber(data.power) })
				end
			end
		end
		return out
	end

	function self.leadCoverage()
		local p = Tracker.getPokemon(1, true)
		if not p or not PokemonData.isValid(p.pokemonID) then return nil end
		local stab = {}
		for _, t in ipairs((PokemonData.Pokemon[p.pokemonID] or {}).types or {}) do stab[t] = true end
		return self.coverage(self.leadMoves(p), stab, chart())
	end

	function self.getLines()
		local cov = self.leadCoverage()
		if not cov then return { "Coverage:", "no Pokemon in your party yet" } end
		return self.describe(cov)
	end

	local function isOurs()
		return carouselIndex ~= nil and TrackerScreen.carouselIndex == carouselIndex and Program.currentScreen == TrackerScreen
	end

	function self.afterRedraw()
		if not isOurs() then return end
		local x = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN + 1
		local shadow = Utils.calcShadowColor(Theme.COLORS["Lower box background"])
		local lines = self.getLines()
		Drawing.drawText(x, 136, lines[1] or "", Theme.COLORS["Lower box text"], shadow)
		Drawing.drawText(x, 145, lines[2] or "", Theme.COLORS["Lower box text"], shadow)
	end

	---------------------------------------------------------------- full table screen

	local PAGE_SIZE = 9
	local Screen = { pageNum = 1, totalPages = 2 }
	Screen.Buttons = {}
	self._screen = Screen

	function Screen.refreshButtons() end

	function Screen.checkInput(xmouse, ymouse)
		Input.checkButtonsClicked(xmouse, ymouse, Screen.Buttons)
	end

	function self.rowsForPage(cov, pageNum)
		local rows = {}
		local first = (pageNum - 1) * PAGE_SIZE + 1
		for i = first, math.min(#self.TYPES, first + PAGE_SIZE - 1) do
			local def = self.TYPES[i]
			local c = (cov or {})[def] or {}
			local name = def:sub(1, 1):upper() .. def:sub(2)
			table.insert(rows, { type = def, name = name, mult = c.mult, text = self.multText(c.mult), move = c.move or "" })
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
		Drawing.drawText(x, Constants.SCREEN.MARGIN - 2, "LEAD COVERAGE", Theme.COLORS["Header text"], Utils.calcShadowColor(Theme.COLORS["Main background"]))
		gui.drawRectangle(x, y, w, h, Theme.COLORS["Lower box border"], fill)
		local cov = self.leadCoverage()
		local text = Theme.COLORS["Lower box text"]
		if not cov or not self.summarize(cov).any then
			Drawing.drawText(x + 3, y + 3, "No damaging moves on your lead.", text, shadow)
		else
			local lineY = y + 2
			Drawing.drawText(x + 2, lineY, "Type", text, shadow)
			Drawing.drawText(x + 46, lineY, "Best", text, shadow)
			Drawing.drawText(x + 72, lineY, "Move", text, shadow)
			lineY = lineY + 12
			for _, r in ipairs(self.rowsForPage(cov, Screen.pageNum)) do
				local color = text
				if r.mult and r.mult >= 2 then color = Theme.COLORS["Positive text"]
				elseif r.mult and r.mult < 1 then color = Theme.COLORS["Negative text"] end
				Drawing.drawText(x + 2, lineY, r.name, text, shadow)
				Drawing.drawText(x + 46, lineY, r.text, color, shadow)
				Drawing.drawText(x + 72, lineY, r.move:sub(1, 13), text, shadow)
				lineY = lineY + 11
			end
		end
		for _, button in pairs(Screen.Buttons) do
			Drawing.drawButton(button, shadow)
		end
	end

	local function buildScreen()
		local x = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN
		local boxColors = { "Lower box border", "Lower box background" }
		Screen.Buttons.Back = Drawing.createUIElementBackButton(function() Program.changeScreenView(TrackerScreen) end)
		Screen.Buttons.Prev = {
			type = Constants.ButtonTypes.FULL_BORDER, getText = function() return "<" end, textColor = "Lower box text",
			box = { x + 40, Constants.SCREEN.MARGIN + 136, 10, 10 }, boxColors = boxColors,
			onClick = function() Screen.pageNum = 1 Program.redraw(true) end,
		}
		Screen.Buttons.Page = {
			type = Constants.ButtonTypes.NO_BORDER, textColor = "Lower box text",
			getText = function() return string.format("%d/%d", Screen.pageNum, Screen.totalPages) end,
			box = { x + 54, Constants.SCREEN.MARGIN + 135, 30, 10 },
		}
		Screen.Buttons.Next = {
			type = Constants.ButtonTypes.FULL_BORDER, getText = function() return ">" end, textColor = "Lower box text",
			box = { x + 84, Constants.SCREEN.MARGIN + 136, 10, 10 }, boxColors = boxColors,
			onClick = function() Screen.pageNum = 2 Program.redraw(true) end,
		}
	end

	function self.configureOptions()
		Screen.pageNum = 1
		Program.changeScreenView(Screen)
	end

	---------------------------------------------------------------- lifecycle

	function self.startup()
		buildScreen()
		local items = TrackerScreen.CarouselItems
		carouselIndex = #items + 1
		items[carouselIndex] = {
			type = carouselIndex,
			framesToShow = 180,
			canShow = function()
				if not Main.IsOnBizhawk() or not TrackerAPI.hasGameStarted() then return false end
				return Battle.isViewingOwn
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
return TPCoverage
