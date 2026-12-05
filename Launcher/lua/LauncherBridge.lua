-- Ironmon Launcher bridge: an Ironmon Tracker extension that writes run progress and deaths to the
-- launcher's attempt log (a JSON-lines file). The launcher installs and enables this automatically.

local function LauncherBridge()
	local self = {}
	self.version = "1.0"
	self.name = "Launcher Bridge"
	self.author = "Ironmon Launcher"
	self.description = "Logs every attempt (lead, level, badges, deaths) to the Ironmon Launcher."
	self.requiredExtKeys = {}

	local KEY = "LauncherBridge"
	local eventsPath = nil
	local profile = nil
	local active = false
	local lastKey = ""
	local lastStatusTime = 0
	local lastGameOver = nil
	local battle = nil
	local attemptOverride = nil   -- an Original run: the launcher says which attempt this is (no tracker seeds)
	local function attemptNo() return attemptOverride or Main.currentSeed end

	-- JSON encoding ---------------------------------------------------------
	local function esc(s)
		s = tostring(s)
		s = s:gsub('[%c"\\]', function(c)
			if c == '"' then return '\\"' end
			if c == "\\" then return "\\\\" end
			return string.format("\\u%04x", c:byte())
		end)
		return '"' .. s .. '"'
	end
	local function encode(v)
		local t = type(v)
		if t == "nil" then return "null" end
		if t == "boolean" then return v and "true" or "false" end
		if t == "number" then return (v ~= v or v == math.huge or v == -math.huge) and "null" or tostring(v) end
		if t == "table" then
			local parts = {}
			if #v > 0 then   -- a list (the team): [a, b, ...]
				for _, val in ipairs(v) do table.insert(parts, encode(val)) end
				return "[" .. table.concat(parts, ",") .. "]"
			end
			for k, val in pairs(v) do
				table.insert(parts, esc(k) .. ":" .. encode(val))
			end
			return "{" .. table.concat(parts, ",") .. "}"
		end
		return esc(v)
	end

	local function emit(evType, data)
		if not active or not eventsPath then return end
		data = data or {}
		data.type = evType
		data.t = os.time()
		data.profile = profile
		data.attempt = attemptNo()
		data.game = GameSettings.versioncolor
		data.rom = GameSettings.getRomName()
		local f = io.open(eventsPath, "a")
		if f then
			f:write(encode(data) .. "\n")
			f:close()
		end
	end

	-- Game data helpers -----------------------------------------------------
	local function monInfo(p)
		if type(p) ~= "table" or not PokemonData.isValid(p.pokemonID) then return nil end
		local info = PokemonData.Pokemon[p.pokemonID] or {}
		return { species = info.name, level = p.level, hp = p.curHP, maxhp = (p.stats or {}).hp }
	end

	local function badgeCount()
		local n = 0
		for _, has in pairs(TrackerAPI.getBadgeList() or {}) do
			if has then n = n + 1 end
		end
		return n
	end

	local function location()
		local ok, name = pcall(RouteData.getRouteOrAreaName, TrackerAPI.getMapId(), true)
		if ok and name and name ~= "Unknown Area" then return (name:gsub("%s+$", "")) end
		return nil
	end

	-- the whole party, for the death recap's team line: [{name, level}]
	local function team()
		local out = {}
		for i = 1, 6 do
			local m = monInfo(Tracker.getPokemon(i, true))
			if m and m.species then table.insert(out, { name = m.species, level = m.level }) end
		end
		return out
	end

	local function snapshot()
		return {
			lead = monInfo(Tracker.getPokemon(1, true)),
			team = team(),
			badges = badgeCount(),
			location = location(),
			playtime = Tracker.Data and Tracker.Data.playtime or nil,
		}
	end

	local function readSeed()
		local path = FileManager.dir .. (profile or "") .. " AutoRandomized.gba.log"
		local f = io.open(path, "r")
		if not f then return nil end
		local seed
		for line in f:lines() do
			seed = line:match("^Random Seed:%s*(%d+)")
			if seed then break end
		end
		f:close()
		return seed
	end

	-- Per-attempt files (seed log + death screenshot) kept by the launcher ----------
	local runsDir = nil
	local function runFile(suffix)
		if not runsDir then return nil end
		return string.format("%s%s #%s %s", runsDir, profile or "Unknown", tostring(attemptNo() or 0), suffix)
	end

	local function copySeedLog()
		local dest = runFile("seed.log")
		if not dest then return end
		local existing = io.open(dest, "r")
		if existing then existing:close() return end
		local src = io.open(FileManager.dir .. (profile or "") .. " AutoRandomized.gba.log", "rb")
		if not src then return end
		local text = src:read("*a")
		src:close()
		local out = io.open(dest, "wb")
		if out then out:write(text) out:close() end
	end

	local function takeScreenshot()
		local dest = runFile("death.png")
		if not dest or not Main.IsOnBizhawk() then return nil end
		local ok = pcall(function() client.screenshot(dest) end)
		return ok and dest or nil
	end

	-- Fresh save for every new seed --------------------------------------------
	-- Each new seed reuses the same ROM file name, so BizHawk would load the last attempt's save and you'd
	-- need Up+B+Select. When the tracker loads the next seed, close the old ROM first (BizHawk writes its save),
	-- move that save aside to .previous, then open the new seed with a blank save.
	local saveRamDir = nil
	local function moveSaveAside(romPath)
		if not saveRamDir then return end
		local name = tostring(romPath or ""):match("([^/\\]+)%.[^./\\]+$")
		if not name or not name:find("AutoRandomized", 1, true) then return end
		local p = saveRamDir .. name .. ".SaveRAM"
		local function exists(path)
			local h = io.open(path, "rb")
			if h then h:close() return true end
			return false
		end
		if not exists(p) then return end
		-- never delete a save: an older .previous gets a date stamp first (SAVES.md #2)
		local prev = p .. ".previous"
		if exists(prev) then
			local stamp = os.date("%Y%m%d-%H%M%S")
			local old, n = prev .. "-" .. stamp, 1
			while exists(old) do n = n + 1; old = prev .. "-" .. stamp .. "-" .. n end
			os.rename(prev, old)
		end
		os.rename(p, prev)
	end

	local pickSram  -- defined with the crash-safety flush below; re-run after a new seed opens
	local function installFreshSaveHook()
		if LauncherBridgeHookedLoadRom or type(Main.LoadRom) ~= "function" or not Main.IsOnBizhawk() then return end
		LauncherBridgeHookedLoadRom = true
		local originalLoadRom = Main.LoadRom
		Main.LoadRom = function(filepath, ...)
			local realOpen = client.openrom
			local patched = pcall(function()
				client.openrom = function(path, ...)
					pcall(client.closerom)
					pcall(moveSaveAside, path)
					local r = realOpen(path, ...)
					pcall(pickSram)
					return r
				end
			end)
			local ok, result = pcall(originalLoadRom, filepath, ...)
			if patched then pcall(function() client.openrom = realOpen end) end
			if not ok then error(result, 0) end
			return result
		end
	end

	-- Commands from the launcher window (speed buttons etc.) ------------------------
	-- The launcher writes one line "<id> <command> <arg>" to a file; each new id runs once.
	local commandsPath, lastCommandId = nil, nil
	local function readCommand()
		if not commandsPath then return nil end
		local f = io.open(commandsPath, "r")
		if not f then return nil end
		local line = f:read("*l")
		f:close()
		if not line then return nil end
		return line:match("^(%S+)%s+(%S+)%s*(%S*)")
	end
	-- BizHawk's real speed for the launcher's speed buttons (it changes with - and =, the menu, or the buttons):
	-- written next to the commands file, only when it changes.
	local speedPath, lastSpeed = nil, nil
	local function reportSpeed()
		if not speedPath then return end
		local ok, pct = pcall(function() return client.getconfig().SpeedPercent end)
		pct = ok and tonumber(pct) or nil
		if not pct or pct == lastSpeed then return end
		local f = io.open(speedPath, "w")
		if f then f:write(tostring(math.floor(pct)), "\n") f:close() lastSpeed = pct end
	end
	local function checkCommands()
		pcall(reportSpeed)
		local id, cmd, arg = readCommand()
		if not id or id == lastCommandId then return end
		lastCommandId = id
		if cmd == "speed" then
			local pct = tonumber(arg)
			if pct and pct >= 1 and pct <= 6400 then pcall(client.speedmode, math.floor(pct)) end
		elseif cmd == "screenshot" then
			local dest = runFile and runFile(os.date("%Y%m%d-%H%M%S") .. ".png")
			pcall(function() if dest then client.screenshot(dest) else client.screenshot() end end)
		end
	end

	-- Crash safety (SAVES.md #1) ---------------------------------------------
	-- BizHawk writes SaveRAM to disk only when the ROM closes, so a crash or a hard kill would lose every in-game save
	-- since the game opened. Watch cart RAM about once a second of real time; when it has changed and then held still
	-- for one check (the game finished writing), call client.saveram(). Without a cart RAM domain, flush every 30 s.
	local sramDomain, sramSize, lastSample, flushedHash, lastFlushCheck, lastFallback = nil, 0, nil, nil, 0, 0
	pickSram = function()
		sramDomain, sramSize, lastSample, flushedHash = nil, 0, nil, nil
		local ok, list = pcall(memory.getmemorydomainlist)
		if not ok or type(list) ~= "table" then return end
		local names = {}
		for _, n in ipairs(list) do names[n] = true end
		for _, n in ipairs({ "SRAM", "Flash", "FLASH", "EEPROM", "SaveRAM", "CartRAM", "Cart RAM" }) do
			if names[n] then
				local okSize, size = pcall(memory.getmemorydomainsize, n)
				if okSize and tonumber(size) and tonumber(size) > 0 then
					sramDomain, sramSize = n, tonumber(size)
					return
				end
			end
		end
	end
	local function sramHash()
		if memory.hash_region then
			local ok, h = pcall(memory.hash_region, 0, sramSize, sramDomain)
			if ok and h then return h end
		end
		local arr = memory.read_bytes_as_array and memory.read_bytes_as_array(0, sramSize, sramDomain) or {}
		local a, b = 1, 0
		for i = 0, sramSize do
			local v = arr[i]
			if v then a = (a + v) % 65521; b = (b + a) % 65521 end
		end
		return b * 65536 + a
	end
	local function checkFlush()
		if not client.saveram then return end
		local now = os.clock()
		if sramDomain then
			if now - lastFlushCheck < 1.0 then return end
			lastFlushCheck = now
			local h = sramHash()
			if flushedHash == nil then flushedHash, lastSample = h, h return end
			if h ~= lastSample then lastSample = h return end
			if h ~= flushedHash then
				client.saveram()
				flushedHash = h
			end
		elseif now - lastFallback >= 30 then
			lastFallback = now
			client.saveram()
		end
	end
	local function installSaveFlush()
		if not (event and event.onframeend) then return end
		pcall(event.unregisterbyname, "LauncherBridgeSaves")
		pcall(pickSram)
		pcall(event.onframeend, function() pcall(checkFlush) end, "LauncherBridgeSaves")
	end

	-- Tracker hooks ---------------------------------------------------------
	function self.startup()
		saveRamDir = TrackerAPI.getExtensionSetting(KEY, "SaveRamDir")
		if type(saveRamDir) ~= "string" or saveRamDir == "" then saveRamDir = nil
		elseif not saveRamDir:match("[/\\]$") then saveRamDir = saveRamDir .. "\\" end
		pcall(installFreshSaveHook)
		pcall(installSaveFlush)
		commandsPath = TrackerAPI.getExtensionSetting(KEY, "CommandsFile")
		if type(commandsPath) ~= "string" or commandsPath == "" then commandsPath = nil end
		lastCommandId = select(1, readCommand())  -- don't replay an old command
		speedPath = commandsPath and (commandsPath:match("^(.*[/\\])") or "") .. "bizhawk_speed.txt" or nil
		lastSpeed = nil
		-- The tracker refocuses BizHawk with os.execute("AppActivate(...)"), which isn't a command: Windows shows a
		-- console window with an error for a moment. The launcher gives the game the keyboard itself.
		if Program and Program.focusBizhawkWindow then Program.focusBizhawkWindow = function() end end
		-- The tracker's data hooks don't run on the title screen or in menus, so the speed buttons also poll
		-- from BizHawk's own frame event, about four times a second of real time (cheap at any speed).
		if commandsPath and event and event.onframeend then
			pcall(event.unregisterbyname, "LauncherBridgeCommands")
			local lastCheck = 0
			pcall(event.onframeend, function()
				local now = os.clock()
				if now - lastCheck >= 0.25 then
					lastCheck = now
					pcall(checkCommands)
				end
			end, "LauncherBridgeCommands")
		end
		eventsPath = TrackerAPI.getExtensionSetting(KEY, "EventsFile")
		if type(eventsPath) ~= "string" or eventsPath == "" then
			eventsPath = FileManager.dir .. "launcher_events.jsonl"
		end
		runsDir = TrackerAPI.getExtensionSetting(KEY, "RunsDir")
		if type(runsDir) ~= "string" or runsDir == "" then runsDir = nil
		elseif not runsDir:match("[/\\]$") then runsDir = runsDir .. "\\" end
		local settingsFile = Options.FILES and Options.FILES["Settings File"] or ""
		profile = FileManager.extractFileNameFromPath(settingsFile)
		-- Only log real attempts: the randomized ROM made from the active New Run settings
		active = (GameSettings.getRomName() or ""):find("AutoRandomized", 1, true) ~= nil
		-- An Original run (the clean game): BizHawk reports its database name, not the file's, and the settings
		-- file belongs to some other mode, so the launcher passes the run's name and attempt (core.configure_tracker)
		local override = TrackerAPI.getExtensionSetting(KEY, "Profile")
		attemptOverride = nil
		if type(override) == "string" and override ~= "" then
			profile, active = override, true
			attemptOverride = tonumber(TrackerAPI.getExtensionSetting(KEY, "Attempt") or "")
		end
		lastKey, lastStatusTime, battle = "", 0, nil
		lastGameOver = GameOverScreen.status
		local data = snapshot()
		data.seed = readSeed()
		if active then pcall(copySeedLog) end
		emit("session", data)
	end

	function self.afterProgramDataUpdate()
		pcall(checkCommands)
		if not active then return end
		-- Game over (or win) detection, using the Tracker's own rules
		local status = GameOverScreen.status
		if status ~= lastGameOver then
			local S = GameOverScreen.Statuses
			if status == S.LOST or status == S.WON then
				local data = snapshot()
				data.result = (status == S.WON) and "won" or "lost"
				data.battle = battle
				data.screenshot = takeScreenshot()
				emit("game_over", data)
			elseif status == S.STILL_PLAYING and (lastGameOver == S.LOST or lastGameOver == S.WON) then
				emit("continued", snapshot())
			end
			lastGameOver = status
		end

		-- Status: only when something meaningful changed, or once a minute
		local snap = snapshot()
		local lead = snap.lead or {}
		local key = string.format("%s|%s|%s|%s", lead.species or "", lead.level or "", snap.badges or "", snap.location or "")
		local now = os.time()
		if key ~= lastKey or now - lastStatusTime >= 60 then
			lastKey, lastStatusTime = key, now
			emit("status", snap)
		end
	end

	function self.afterBattleBegins()
		if Battle.isWildEncounter then
			battle = { wild = true }
			return
		end
		local id = Battle.opposingTrainerId or 0
		local game = TrackerAPI.getTrainerGameData(id) or {}
		local info = TrainerData.getTrainerInfo(id) or {}
		local cls = info.class or {}
		local name = (game.trainerClass or "") .. " " .. (game.trainerName or "")
		battle = {
			trainerId = id,
			trainer = (name:gsub("^%s+", ""):gsub("%s+$", "")),
			group = cls.group or "Other",
			final = TrainerData.FinalTrainer and TrainerData.FinalTrainer[id] or false,
		}
	end

	function self.afterBattleDataUpdate()
		if not battle or not Battle.inActiveBattle() then return end
		local enemy = monInfo(Tracker.getPokemon(Battle.Combatants.LeftOther or 1, false))
		if enemy then battle.enemy = enemy end
	end

	function self.afterBattleEnds()
		if not battle or battle.wild then return end
		local outcome = TrackerAPI.getBattleOutcome()
		local data = snapshot()
		data.battle = battle
		data.outcome = ({ [1] = "won", [2] = "lost", [3] = "draw", [4] = "fled" })[outcome] or tostring(outcome)
		emit("battle_end", data)
	end

	return self
end
return LauncherBridge
