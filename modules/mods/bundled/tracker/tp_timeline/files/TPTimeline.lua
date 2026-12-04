-- Run Timeline: an Ironmon Tracker extension (part of Ironmon Launcher's Tracker Plus set).
-- Keeps a timeline of the current run, stamped with play time and your lead's level: badges, bosses
-- beaten (gym leaders, Elite Four, rivals, team bosses), level-ups, evolutions, new leads (pivots) and the
-- lead fainting. The latest event shows briefly in the tracker's rotating info box; the whole list is on
-- its own screen (Settings > Extensions > Run Timeline > Options). It is saved next to the extension
-- (TPTimeline.txt, tab-separated) so it survives restarts and other tools can read it.
--
-- Ironmon-fair: it only records what already happened on screen.
-- Pure Lua on the Tracker's own API; no other files or libraries.

local function TPTimeline()
	local self = {}
	self.version = "1.1"
	self.name = "Run Timeline"
	self.author = "Ironmon Launcher"
	self.description = "Keeps a timeline of the run with play time and lead level: badges, bosses beaten, level-ups, evolutions, new leads and faints. Open the full list with the Options button."
	self.requiredExtKeys = {}

	local FILE = "TPTimeline.txt"
	local PREVIOUS = "TPTimeline_previous.txt"
	local SHOW_SECONDS = 12 -- how long a new event stays in the info box
	local BOSS_GROUPS = { ["Gym"] = true, ["Elite 4"] = true, ["Rival"] = true, ["Boss"] = true }

	local run = { id = "", events = {} } -- events: { t = seconds, lv = level, kind = "badge", text = "..." }
	local last = nil                      -- last observed state, for diffs
	local carouselIndex = nil
	local lastEventShownAt = nil          -- os.time() when the newest event was added

	---------------------------------------------------------------- pure logic (tested outside the Tracker)

	function self.formatTime(seconds)
		seconds = math.max(0, math.floor(seconds or 0))
		return string.format("%d:%02d:%02d", seconds // 3600, (seconds % 3600) // 60, seconds % 60)
	end

	-- Events between two observed states. A state is
	--   { badges = {bool x8}, lead = { personality, pokemonID, name, level, curHP } or nil, enemyName = "...",
	--     badgeMap = true/false (on a map where a badge can be earned) or nil (unknown) }
	function self.diff(prev, cur)
		local out = {}
		if not prev or not cur then return out end
		-- badgeMap: false when the player isn't somewhere a badge can be earned (cur.badgeMap nil: unknown, allowed).
		-- Loading a save looks like badges appearing out of nowhere, on the title or overworld map, so it never counts.
		for i = 1, 8 do
			if cur.badges[i] and not prev.badges[i] and cur.badgeMap ~= false then
				table.insert(out, { kind = "badge", text = string.format("Badge %d earned", i) })
			end
		end
		local a, b = prev.lead, cur.lead
		if b and (b.personality or 0) ~= 0 then
			if not a or a.personality ~= b.personality then
				if a and (a.personality or 0) ~= 0 then
					table.insert(out, { kind = "lead", text = string.format("New lead: %s Lv %d", b.name, b.level) })
				end
			else
				if a.pokemonID ~= b.pokemonID then
					table.insert(out, { kind = "evolve", text = string.format("%s evolved into %s", a.name, b.name) })
				end
				if b.level > a.level then
					table.insert(out, { kind = "level", text = string.format("%s reached Lv %d", b.name, b.level) })
				end
				if (a.curHP or 0) > 0 and (b.curHP or 0) == 0 then
					local by = (cur.enemyName and cur.enemyName ~= "") and (" to " .. cur.enemyName) or ""
					table.insert(out, { kind = "faint", text = string.format("%s fainted%s", b.name, by) })
				end
			end
		end
		return out
	end

	-- "Beat <class> <name>" for a won battle against a boss-type trainer, else nil
	function self.bossEvent(outcome, group, className, trainerName)
		if outcome ~= 1 or not BOSS_GROUPS[group or ""] then return nil end
		local who = ((className or "") .. " " .. (trainerName or "")):gsub("^%s+", ""):gsub("%s+$", "")
		if who == "" then who = group end
		return { kind = "boss", text = "Beat " .. who }
	end

	function self.serialize(r)
		local lines = { "run\t" .. (r.id or "") }
		for _, e in ipairs(r.events) do
			local text = tostring(e.text or ""):gsub("[\t\r\n]", " ")
			table.insert(lines, string.format("%d\t%d\t%s\t%s", e.t or 0, e.lv or 0, e.kind or "", text))
		end
		return table.concat(lines, "\n") .. "\n"
	end

	function self.parse(text)
		local r = { id = "", events = {} }
		for line in tostring(text or ""):gmatch("[^\r\n]+") do
			local id = line:match("^run\t(.*)$")
			if id then
				r.id = id
			else
				local t, lv, kind, msg = line:match("^(%d+)\t(%d+)\t([^\t]*)\t(.*)$")
				if t then table.insert(r.events, { t = tonumber(t), lv = tonumber(lv), kind = kind, text = msg }) end
			end
		end
		return r
	end

	-- The events (newest first) for page n of pageSize
	function self.page(events, n, pageSize)
		local out = {}
		local total = #events
		local first = total - (n - 1) * pageSize
		for i = first, math.max(1, first - pageSize + 1), -1 do
			if events[i] then table.insert(out, events[i]) end
		end
		return out, math.max(1, math.ceil(total / pageSize))
	end

	-- Shortens text to n characters, ending in "." when cut
	function self.fit(text, n)
		text = tostring(text or "")
		if #text <= n then return text end
		return text:sub(1, n - 1) .. "."
	end

	-- for tests
	self._run = function() return run end

	-- One observation step: (events, state to keep). With no Pokemon in the party (title screen, or the moment
	-- before a save loads) nothing is compared and the baseline starts over, so loading a save never reads as
	-- "Badge 1 earned" or a level-up.
	function self.step(prev, cur)
		if not cur or not cur.lead then return {}, nil end
		return self.diff(prev, cur), cur
	end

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

	local function writeFile(path, text)
		local f = io.open(path, "w")
		if not f then return false end
		f:write(text)
		f:close()
		return true
	end

	local function save()
		writeFile(filePath(FILE), self.serialize(run))
	end

	local function currentRunId()
		local data = Tracker.Data or {}
		if (data.trainerID or 0) == 0 then return nil end
		return string.format("%s-%s", tostring(data.romHash or ""), tostring(data.trainerID))
	end

	local function leadState()
		local p = Tracker.getPokemon(1, true)
		if not p or (p.personality or 0) == 0 or p.isEgg == 1 then return nil end
		local mon = PokemonData.Pokemon[p.pokemonID] or {}
		return { personality = p.personality, pokemonID = p.pokemonID, name = mon.name or "?", level = p.level or 0, curHP = p.curHP or 0 }
	end

	-- The badges in game memory right now. The Tracker's own badge list (TrackerAPI.getBadgeList) refreshes only
	-- every 3 seconds, so just after a save loads it still shows none, and the next refresh would read as
	-- "Badge 1 earned". Reading the bits the same way the Tracker does avoids that.
	function self.badgesNow()
		if type(Program.readBadgeBits) ~= "function" then return TrackerAPI.getBadgeList() end
		local ok, bits = pcall(Program.readBadgeBits)
		if not ok or type(bits) ~= "number" then return TrackerAPI.getBadgeList() end
		local out = {}
		for i = 1, 8 do out[i] = Utils.getbits(bits, i - 1, 1) ~= 0 end
		return out
	end

	local function observe()
		local enemyName = ""
		if Battle.inActiveBattle() then
			local e = Tracker.getPokemon(Battle.Combatants and Battle.Combatants.LeftOther or 1, false)
			if e and PokemonData.isValid(e.pokemonID) then
				enemyName = string.format("%s Lv %d", PokemonData.Pokemon[e.pokemonID].name, e.level or 0)
			end
		end
		local badgeMaps = type(RouteData) == "table" and type(RouteData.Locations) == "table" and RouteData.Locations.CanObtainBadge
		local badgeMap = nil
		if type(badgeMaps) == "table" and next(badgeMaps) ~= nil then badgeMap = badgeMaps[TrackerAPI.getMapId()] == true end
		return { badges = self.badgesNow(), lead = leadState(), enemyName = enemyName, badgeMap = badgeMap }
	end

	local function addEvent(e, level)
		e.t = (Tracker.Data and Tracker.Data.playtime) or 0
		e.lv = level or 0
		table.insert(run.events, e)
		lastEventShownAt = os.time()
		save()
	end

	local function startRunIfNew()
		local id = currentRunId()
		if not id or id == run.id then return end
		if run.id ~= "" and #run.events > 0 then
			writeFile(filePath(PREVIOUS), self.serialize(run))
		end
		run = { id = id, events = {} }
		last = nil
		local lead = leadState()
		if lead then addEvent({ kind = "start", text = string.format("Run started with %s", lead.name) }, lead.level) else save() end
	end

	function self.afterProgramDataUpdate()
		if not TrackerAPI.hasGameStarted() then return end
		startRunIfNew()
		if run.id == "" then return end
		local cur = observe()
		local events
		events, last = self.step(last, cur)
		for _, e in ipairs(events) do
			addEvent(e, cur.lead and cur.lead.level)
		end
	end

	function self.afterBattleEnds()
		local trainerId = TrackerAPI.getOpponentTrainerId()
		if not trainerId or trainerId <= 0 or run.id == "" then return end
		local info = TrainerData.getTrainerInfo(trainerId) or {}
		local group = info.class and info.class.group
		local game = TrackerAPI.getTrainerGameData(trainerId) or {}
		local e = self.bossEvent(TrackerAPI.getBattleOutcome(), group, game.trainerClass, game.trainerName)
		if e then
			local lead = leadState()
			addEvent(e, lead and lead.level)
		end
	end

	---------------------------------------------------------------- info box slot

	local function isOurs()
		return carouselIndex ~= nil and TrackerScreen.carouselIndex == carouselIndex and Program.currentScreen == TrackerScreen
	end

	local function recentEvent()
		if not lastEventShownAt or os.time() - lastEventShownAt > SHOW_SECONDS then return nil end
		return run.events[#run.events]
	end

	function self.afterRedraw()
		if not isOurs() then return end
		local e = recentEvent() or run.events[#run.events]
		if not e then return end
		local x = Constants.SCREEN.WIDTH + Constants.SCREEN.MARGIN + 1
		local shadow = Utils.calcShadowColor(Theme.COLORS["Lower box background"])
		Drawing.drawText(x, 136, self.fit(e.text, 34), Theme.COLORS["Lower box text"], shadow)
		Drawing.drawText(x, 145, string.format("at %s, lead Lv %d", self.formatTime(e.t), e.lv or 0), Theme.COLORS["Lower box text"], shadow)
	end

	---------------------------------------------------------------- full timeline screen

	local PAGE_SIZE = 11
	local Screen = { pageNum = 1, totalPages = 1 }
	Screen.Buttons = {}

	function Screen.refreshButtons() end

	function Screen.checkInput(xmouse, ymouse)
		Input.checkButtonsClicked(xmouse, ymouse, Screen.Buttons)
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
		Drawing.drawText(x, Constants.SCREEN.MARGIN - 2, "RUN TIMELINE", Theme.COLORS["Header text"], Utils.calcShadowColor(Theme.COLORS["Main background"]))
		gui.drawRectangle(x, y, w, h, Theme.COLORS["Lower box border"], fill)

		local events, pages = self.page(run.events, Screen.pageNum, PAGE_SIZE)
		Screen.totalPages = pages
		if Screen.pageNum > pages then Screen.pageNum = pages end
		if #events == 0 then
			Drawing.drawText(x + 3, y + 3, "Nothing yet. Events appear as you play.", Theme.COLORS["Lower box text"], shadow)
		end
		local lineY = y + 2
		for _, e in ipairs(events) do
			local color = Theme.COLORS["Lower box text"]
			if e.kind == "faint" then color = Theme.COLORS["Negative text"] end
			if e.kind == "badge" or e.kind == "boss" then color = Theme.COLORS["Positive text"] end
			Drawing.drawText(x + 2, lineY, self.formatTime(e.t), Theme.COLORS["Lower box text"], shadow)
			Drawing.drawText(x + 38, lineY, self.fit(e.text, 21), color, shadow)
			lineY = lineY + 11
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
			isVisible = function() return Screen.totalPages > 1 end,
			onClick = function() Screen.pageNum = math.max(1, Screen.pageNum - 1) Program.redraw(true) end,
		}
		Screen.Buttons.Page = {
			type = Constants.ButtonTypes.NO_BORDER, textColor = "Lower box text",
			getText = function() return string.format("%d/%d", Screen.pageNum, Screen.totalPages) end,
			box = { x + 54, Constants.SCREEN.MARGIN + 135, 30, 10 },
			isVisible = function() return Screen.totalPages > 1 end,
		}
		Screen.Buttons.Next = {
			type = Constants.ButtonTypes.FULL_BORDER, getText = function() return ">" end, textColor = "Lower box text",
			box = { x + 84, Constants.SCREEN.MARGIN + 136, 10, 10 }, boxColors = boxColors,
			isVisible = function() return Screen.totalPages > 1 end,
			onClick = function() Screen.pageNum = math.min(Screen.totalPages, Screen.pageNum + 1) Program.redraw(true) end,
		}
	end

	function self.configureOptions()
		Screen.pageNum = 1
		Program.changeScreenView(Screen)
	end

	---------------------------------------------------------------- lifecycle

	function self.startup()
		local text = readFile(filePath(FILE))
		if text then run = self.parse(text) end
		buildScreen()
		local items = TrackerScreen.CarouselItems
		carouselIndex = #items + 1
		items[carouselIndex] = {
			type = carouselIndex,
			framesToShow = 150,
			canShow = function()
				if not Main.IsOnBizhawk() then return false end
				return recentEvent() ~= nil and Battle.isViewingOwn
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
return TPTimeline
