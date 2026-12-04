-- Boss Level Check: an Ironmon Tracker extension (part of Ironmon Launcher's Tracker Plus set).
-- Shows, in the tracker's rotating info box, the next gym leader / Elite Four member / champion you
-- haven't beaten, where they are, about how high their strongest Pokemon will be in your ruleset, and
-- how your lead compares.
--
-- Ironmon-fair: the estimate is public information only. It is the boss's highest level in the
-- unmodified game (from the pret disassemblies) put through your ruleset's published level modifiers
-- (Kaizo: +6% from the 60% prereq pass, then +50%). It never reads the boss's party from your ROM, so
-- it can't reveal species, moves or anything the randomizer hid.
-- Pure Lua on the Tracker's own API; no other files or libraries.

local function TPBossCheck()
	local self = {}
	self.version = "1.0"
	self.name = "Boss Level Check"
	self.author = "Ironmon Launcher"
	self.description = "Shows the next boss you haven't beaten, where they are, about how high their strongest Pokemon will be in your ruleset, and your lead's level against it. Uses public vanilla levels and ruleset modifiers only."
	self.requiredExtKeys = {}

	local KEY = "TPBossCheck"
	local MODES = { "auto", "standard", "ultimate", "kaizo", "survival", "superkaizo", "doubles", "vanilla" }
	local MODE_NAMES = { auto = "Auto (from the settings file)", standard = "Standard", ultimate = "Ultimate", kaizo = "Kaizo",
		survival = "Survival", superkaizo = "Super Kaizo", doubles = "Kaizo Doubles", vanilla = "No level change" }

	-- BEGIN GENERATED (tools/build_data.py; do not edit by hand)
	local DATA = {
		families = {
			emerald = {
				{
					ids = { 265 },
					group = "Gym",
					label = "Leader Roxanne",
					where = "Rustboro City",
					ace = 15,
					size = 3,
				},
				{
					ids = { 266 },
					group = "Gym",
					label = "Leader Brawly",
					where = "Dewford Town",
					ace = 19,
					size = 3,
				},
				{
					ids = { 267 },
					group = "Gym",
					label = "Leader Wattson",
					where = "Mauville City",
					ace = 24,
					size = 4,
				},
				{
					ids = { 268 },
					group = "Gym",
					label = "Leader Flannery",
					where = "Lavaridge Town",
					ace = 29,
					size = 4,
				},
				{
					ids = { 269 },
					group = "Gym",
					label = "Leader Norman",
					where = "Petalburg City",
					ace = 31,
					size = 4,
				},
				{
					ids = { 270 },
					group = "Gym",
					label = "Leader Winona",
					where = "Fortree City",
					ace = 33,
					size = 5,
				},
				{
					ids = { 271 },
					group = "Gym",
					label = "Tate & Liza",
					where = "Mossdeep City",
					ace = 42,
					size = 4,
				},
				{
					ids = { 272 },
					group = "Gym",
					label = "Leader Juan",
					where = "Sootopolis City",
					ace = 46,
					size = 5,
				},
				{
					ids = { 261 },
					group = "Elite 4",
					label = "Elite Four Sidney",
					where = "Ever Grande City",
					ace = 49,
					size = 5,
				},
				{
					ids = { 262 },
					group = "Elite 4",
					label = "Elite Four Phoebe",
					where = "Ever Grande City",
					ace = 51,
					size = 5,
				},
				{
					ids = { 263 },
					group = "Elite 4",
					label = "Elite Four Glacia",
					where = "Ever Grande City",
					ace = 53,
					size = 5,
				},
				{
					ids = { 264 },
					group = "Elite 4",
					label = "Elite Four Drake",
					where = "Ever Grande City",
					ace = 55,
					size = 5,
				},
				{
					ids = { 335 },
					group = "Champion",
					label = "Champion Wallace",
					where = "Ever Grande City",
					ace = 58,
					size = 6,
				},
				{
					ids = { 804 },
					group = "Final",
					label = "Steven",
					where = "Meteor Falls",
					ace = 78,
					size = 6,
				},
			},
			rs = {
				{
					ids = { 265 },
					group = "Gym",
					label = "Leader Roxanne",
					where = "Rustboro City",
					ace = 15,
					size = 2,
				},
				{
					ids = { 266 },
					group = "Gym",
					label = "Leader Brawly",
					where = "Dewford Town",
					ace = 18,
					size = 2,
				},
				{
					ids = { 267 },
					group = "Gym",
					label = "Leader Wattson",
					where = "Mauville City",
					ace = 23,
					size = 3,
				},
				{
					ids = { 268 },
					group = "Gym",
					label = "Leader Flannery",
					where = "Lavaridge Town",
					ace = 28,
					size = 3,
				},
				{
					ids = { 269 },
					group = "Gym",
					label = "Leader Norman",
					where = "Petalburg City",
					ace = 31,
					size = 3,
				},
				{
					ids = { 270 },
					group = "Gym",
					label = "Leader Winona",
					where = "Fortree City",
					ace = 33,
					size = 4,
				},
				{
					ids = { 271 },
					group = "Gym",
					label = "Tate & Liza",
					where = "Mossdeep City",
					ace = 42,
					size = 2,
				},
				{
					ids = { 272 },
					group = "Gym",
					label = "Leader Wallace",
					where = "Sootopolis City",
					ace = 43,
					size = 5,
				},
				{
					ids = { 261 },
					group = "Elite 4",
					label = "Elite Four Sidney",
					where = "Ever Grande City",
					ace = 49,
					size = 5,
				},
				{
					ids = { 262 },
					group = "Elite 4",
					label = "Elite Four Phoebe",
					where = "Ever Grande City",
					ace = 51,
					size = 5,
				},
				{
					ids = { 263 },
					group = "Elite 4",
					label = "Elite Four Glacia",
					where = "Ever Grande City",
					ace = 53,
					size = 5,
				},
				{
					ids = { 264 },
					group = "Elite 4",
					label = "Elite Four Drake",
					where = "Ever Grande City",
					ace = 55,
					size = 5,
				},
				{
					ids = { 335 },
					group = "Champion",
					label = "Champion Steven",
					where = "Ever Grande City",
					ace = 58,
					size = 6,
				},
			},
			frlg = {
				{
					ids = { 414 },
					group = "Gym",
					label = "Leader Brock",
					where = "Pewter City",
					ace = 14,
					size = 2,
				},
				{
					ids = { 415 },
					group = "Gym",
					label = "Leader Misty",
					where = "Cerulean City",
					ace = 21,
					size = 2,
				},
				{
					ids = { 416 },
					group = "Gym",
					label = "Leader Lt. Surge",
					where = "Vermilion City",
					ace = 24,
					size = 3,
				},
				{
					ids = { 417 },
					group = "Gym",
					label = "Leader Erika",
					where = "Celadon City",
					ace = 29,
					size = 3,
				},
				{
					ids = { 418 },
					group = "Gym",
					label = "Leader Koga",
					where = "Fuchsia City",
					ace = 43,
					size = 4,
				},
				{
					ids = { 420 },
					group = "Gym",
					label = "Leader Sabrina",
					where = "Saffron City",
					ace = 43,
					size = 4,
				},
				{
					ids = { 419 },
					group = "Gym",
					label = "Leader Blaine",
					where = "Cinnabar Island",
					ace = 47,
					size = 4,
				},
				{
					ids = { 350 },
					group = "Gym",
					label = "Leader Giovanni",
					where = "Viridian City",
					ace = 50,
					size = 5,
				},
				{
					ids = { 410 },
					group = "Elite 4",
					label = "Elite Four Lorelei",
					where = "Indigo Plateau",
					ace = 54,
					size = 5,
				},
				{
					ids = { 411 },
					group = "Elite 4",
					label = "Elite Four Bruno",
					where = "Indigo Plateau",
					ace = 56,
					size = 5,
				},
				{
					ids = { 412 },
					group = "Elite 4",
					label = "Elite Four Agatha",
					where = "Indigo Plateau",
					ace = 58,
					size = 5,
				},
				{
					ids = { 413 },
					group = "Elite 4",
					label = "Elite Four Lance",
					where = "Indigo Plateau",
					ace = 60,
					size = 5,
				},
				{
					ids = { 438, 439, 440 },
					group = "Champion",
					label = "Champion (your rival)",
					where = "Indigo Plateau",
					ace = 63,
					size = 6,
				},
			},
		},
		modifiers = {
			ruby = {
				standard = { 50 },
				ultimate = { 50 },
				kaizo = { 6, 50 },
				survival = { 6, 50 },
				doubles = { 50 },
			},
			sapphire = {
				standard = { 50 },
				ultimate = { 50 },
				kaizo = { 6, 50 },
				survival = { 6, 50 },
				doubles = { 50 },
			},
			emerald = {
				standard = { 50 },
				ultimate = { 50 },
				kaizo = { 6, 50 },
				survival = { 6, 50 },
				superkaizo = { 6, 50 },
				doubles = { 50 },
			},
			firered = {
				standard = { 50 },
				ultimate = { 50 },
				kaizo = { 50 },
				survival = { 50 },
				superkaizo = { 50 },
				doubles = { 50 },
			},
			leafgreen = {
				standard = { 50 },
				ultimate = { 50 },
				kaizo = { 50 },
				survival = { 50 },
				superkaizo = { 50 },
				doubles = { 50 },
			},
		},
		gameFamily = {
			emerald = "emerald",
			ruby = "rs",
			sapphire = "rs",
			firered = "frlg",
			leafgreen = "frlg",
		},
	}
	-- END GENERATED

	local settings = { mode = "auto", showAce = true }
	local carouselIndex = nil

	---------------------------------------------------------------- pure logic (tested outside the Tracker)

	-- Randomizer ZX: level * (1 + modifier/100), rounded half up, capped at 100. Applied once per randomizer pass.
	function self.applyModifiers(level, mods)
		for _, m in ipairs(mods or {}) do
			level = math.min(100, math.floor(level * (1 + m / 100) + 0.5))
		end
		return level
	end

	-- The ruleset named by a randomizer settings file, e.g. "...\Emerald Kaizo.rnqs" or "FRLG Survival.rnqs"
	function self.detectMode(path)
		local name = tostring(path or ""):lower():gsub("\\", "/"):match("([^/]*)$") or ""
		name = name:gsub("%.rnqs$", "")
		if name == "" or name:find("prereq") or name:find("60 percent") then return nil end
		if name:find("super%s*kaizo") then return "superkaizo" end
		if name:find("double") then return "doubles" end
		if name:find("survival") then return "survival" end
		if name:find("ultimate") then return "ultimate" end
		if name:find("kaizo") then return "kaizo" end
		if name:find("standard") then return "standard" end
		return nil
	end

	function self.familyOf(gameNumber)
		return ({ [1] = "rs", [2] = "emerald", [3] = "frlg" })[gameNumber]
	end

	-- Representative game id for the modifier table (Ruby/Sapphire and FireRed/LeafGreen share settings)
	local FAMILY_GAME = { rs = "ruby", emerald = "emerald", frlg = "firered" }

	-- mods list (or nil when unknown) and the mode used
	function self.modifiersFor(family, mode)
		if mode == "vanilla" then return {}, mode end
		local game = FAMILY_GAME[family]
		local byMode = (DATA.modifiers or {})[game] or {}
		if mode and byMode[mode] then return byMode[mode], mode end
		return nil, mode
	end

	-- The first boss in story order with no defeated trainer id. isDefeated(id) -> bool
	function self.nextBoss(family, isDefeated)
		for _, boss in ipairs((DATA.families or {})[family] or {}) do
			local beaten = false
			for _, id in ipairs(boss.ids) do
				if isDefeated(id) then beaten = true break end
			end
			if not beaten then return boss end
		end
		return nil
	end

	-- Two display lines (each at most ~34 characters) for a boss, the mods and the lead's level
	function self.describe(boss, mods, mode, leadLevel)
		if not boss then
			return { "All bosses beaten!", "GG. Nothing left to check." }
		end
		local line1 = string.format("Next: %s", boss.label)
		if #line1 > 34 then line1 = boss.label end
		if not settings.showAce then
			return { line1, boss.where }
		end
		local ace, prefix
		if mods then
			ace = self.applyModifiers(boss.ace, mods)
			prefix = (#mods == 0) and "Ace Lv " or "Ace ~Lv "
		else
			ace = boss.ace
			prefix = "Vanilla ace Lv "
		end
		local line2 = prefix .. ace
		if leadLevel and leadLevel > 0 then
			local diff = leadLevel - ace
			local sign = diff > 0 and "+" or ""
			line2 = string.format("%s, you %d (%s%d)", line2, leadLevel, sign, diff)
		end
		return { line1, line2 }
	end

	---------------------------------------------------------------- tracker glue

	local function currentMode()
		if settings.mode ~= "auto" then return settings.mode end
		local files = Options and Options.FILES or {}
		return self.detectMode(files["Settings File"])
	end

	function self.getLines()
		local family = self.familyOf(GameSettings and GameSettings.game)
		if not family then return { "Boss Level Check:", "this game isn't supported" } end
		local boss = self.nextBoss(family, function(id) return TrackerAPI.hasDefeatedTrainer(id) == true end)
		local mods, mode = self.modifiersFor(family, currentMode())
		local lead = Tracker.getPokemon(1, true) or {}
		return self.describe(boss, mods, mode, lead.level)
	end

	local function isOurs()
		return carouselIndex ~= nil and TrackerScreen.carouselIndex == carouselIndex and Program.currentScreen == TrackerScreen
	end

	local function addCarousel()
		local items = TrackerScreen.CarouselItems
		carouselIndex = #items + 1
		items[carouselIndex] = {
			type = carouselIndex,
			framesToShow = 180,
			canShow = function()
				if not Main.IsOnBizhawk() or not TrackerAPI.hasGameStarted() then return false end
				return Battle.isViewingOwn and not Battle.inActiveBattle()
			end,
			getContentList = function() return {} end, -- drawn in afterRedraw, so the two lines are laid out exactly
		}
	end

	local function removeCarousel()
		if not carouselIndex then return end
		local items = TrackerScreen.CarouselItems
		if carouselIndex == #items then
			items[carouselIndex] = nil
		else -- keep the list contiguous for any extension added after us
			items[carouselIndex] = { type = carouselIndex, framesToShow = 0, canShow = function() return false end,
				getContentList = function() return {} end }
		end
		if TrackerScreen.carouselIndex == carouselIndex then TrackerScreen.carouselIndex = 1 end
		carouselIndex = nil
	end

	local function loadSettings()
		local mode = TrackerAPI.getExtensionSetting(KEY, "mode")
		if mode and MODE_NAMES[mode] then settings.mode = mode end
		local showAce = TrackerAPI.getExtensionSetting(KEY, "showAce")
		if showAce ~= nil then settings.showAce = (showAce == true or showAce == "true") end
	end

	function self.startup()
		loadSettings()
		addCarousel()
	end

	function self.unload()
		removeCarousel()
	end

	function self.afterRedraw()
		if not isOurs() then return end
		local x = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN + 1
		local bg = Theme.COLORS["Lower box background"]
		local shadow = Utils.calcShadowColor(bg)
		local lines = self.getLines()
		Drawing.drawText(x, 136, lines[1] or "", Theme.COLORS["Lower box text"], shadow)
		Drawing.drawText(x, 145, lines[2] or "", Theme.COLORS["Lower box text"], shadow)
	end

	function self.configureOptions()
		if not Main.IsOnBizhawk() then return end
		local labels = {}
		for _, m in ipairs(MODES) do table.insert(labels, MODE_NAMES[m]) end
		local form = forms.newform(330, 170, "Boss Level Check")
		forms.label(form, "Ruleset for the level estimate:", 12, 12, 300, 20)
		local dropdown = forms.dropdown(form, labels, 12, 34, 290, 24)
		forms.settext(dropdown, MODE_NAMES[settings.mode])
		local box = forms.checkbox(form, "Show the boss's estimated ace level", 12, 66)
		forms.setproperty(box, "AutoSize", true)
		forms.setproperty(box, "Checked", settings.showAce)
		forms.button(form, "Save", function()
			local picked = forms.gettext(dropdown)
			for _, m in ipairs(MODES) do
				if MODE_NAMES[m] == picked then settings.mode = m end
			end
			settings.showAce = forms.ischecked(box)
			TrackerAPI.saveExtensionSetting(KEY, "mode", settings.mode)
			TrackerAPI.saveExtensionSetting(KEY, "showAce", settings.showAce)
			forms.destroy(form)
			Program.redraw(true)
		end, 12, 96, 80, 26)
	end

	-- for tests
	self._data = function() return DATA end
	self._settings = settings

	return self
end
return TPBossCheck
