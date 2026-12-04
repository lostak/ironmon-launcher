-- Ironmon Launcher: lightweight tracker for Gen 1 and Gen 2 (BizHawk / Gambatte).
-- Logs lead Pokemon, level, badges, location, trainer battles and deaths to the launcher's attempt log.
-- Hold J + K + Enter (B + A + Start) for about a second to roll a new seed, like the Gen 3 tracker.
-- RAM addresses come from the pret disassembly symbol files (pokered, pokeyellow, pokegold, pokecrystal).

local here = (debug.getinfo(1, "S").source or ""):gsub("^@", ""):match("^(.*[\\/])") or ""
local SESSION_FILE = here .. "..\\data\\gb_session.lua"

local A = {
	rb = { party = 0xD163, mon1 = 0xD16B, hp = 0xD16C, level = 0xD18C, maxhp = 0xD18D, badges = 0xD356, map = 0xD35E,
		battle = 0xD057, class = 0xD031, enemy = 0xCFE5, enemyLevel = 0xCFF3, battleHP = 0xD015, activeSlot = 0xCC2F,
		hours = 0xDA41, minutes = 0xDA43, seconds = 0xDA44 },
	y = { party = 0xD162, mon1 = 0xD16A, hp = 0xD16B, level = 0xD18B, maxhp = 0xD18C, badges = 0xD355, map = 0xD35D,
		battle = 0xD056, class = 0xD030, enemy = 0xCFE4, enemyLevel = 0xCFF2, battleHP = 0xD014, activeSlot = 0xCC2F,
		hours = 0xDA40, minutes = 0xDA42, seconds = 0xDA43 },
	gs = { party = 0xDA22, mon1 = 0xDA2A, hp = 0xDA4C, level = 0xDA49, maxhp = 0xDA4E, badges = 0xD57C, badges2 = 0xD57D,
		mapGroup = 0xDA00, map = 0xDA01, battle = 0xD116, class = 0xD118, enemy = 0xD0EF, enemyLevel = 0xD0FC,
		battleHP = 0xCB1C, activeSlot = 0xCFC6, hours16 = 0xD1EB, minutes = 0xD1ED, seconds = 0xD1EE },
	c = { party = 0xDCD7, mon1 = 0xDCDF, hp = 0xDD01, level = 0xDCFE, maxhp = 0xDD03, badges = 0xD857, badges2 = 0xD858,
		mapGroup = 0xDCB5, map = 0xDCB6, battle = 0xD22D, class = 0xD22F, enemy = 0xD206, enemyLevel = 0xD213,
		battleHP = 0xC63C, activeSlot = 0xD0D4, hours16 = 0xD4C4, minutes = 0xD4C6, seconds = 0xD4C7 },
}

local session, addr
local domain = "WRAM"
local lastKey, lastStatusTime, lastBattle, battleInfo = "", 0, 0, nil
local deadChecks, isOver, comboFrames, message, messageUntil = 0, false, 0, nil, 0

local function loadSession()
	local ok, s = pcall(dofile, SESSION_FILE)
	if ok and type(s) == "table" then
		session = s
		addr = A[s.variant]
	else
		print("[Ironmon Launcher] Couldn't read " .. SESSION_FILE .. " - start games from the Ironmon Launcher.")
	end
end

-- Banked WRAM: bank 0 at C000, bank 1 at D000 (all the addresses we read live there)
local function r8(a)
	local ok, v = pcall(memory.read_u8, a - 0xC000, domain)
	if ok then return v end
	domain = "System Bus"
	return memory.read_u8(a, "System Bus")
end
local function r16(a) return r8(a) * 256 + r8(a + 1) end

local function popcount(x)
	local n = 0
	while x > 0 do n = n + (x % 2); x = math.floor(x / 2) end
	return n
end

local function esc(s)
	return '"' .. tostring(s):gsub('[%c"\\]', function(c)
		if c == '"' then return '\\"' elseif c == "\\" then return "\\\\" end
		return string.format("\\u%04x", c:byte())
	end) .. '"'
end
local function encode(v)
	local t = type(v)
	if t == "nil" then return "null" elseif t == "boolean" then return v and "true" or "false"
	elseif t == "number" then return tostring(v)
	elseif t == "table" then
		local parts = {}
		for k, val in pairs(v) do table.insert(parts, esc(k) .. ":" .. encode(val)) end
		return "{" .. table.concat(parts, ",") .. "}"
	end
	return esc(v)
end

local function emit(evType, data)
	if not session then return end
	data = data or {}
	data.type, data.t = evType, os.time()
	data.profile, data.attempt, data.gen, data.variant = session.profile, session.attempt, session.gen, session.variant
	local f = io.open(session.events, "a")
	if f then f:write(encode(data) .. "\n"); f:close() end
end

local function lead()
	local count = r8(addr.party)
	if count < 1 or count > 6 then return nil end
	local level = r8(addr.level)
	local maxhp = r16(addr.maxhp)
	if level < 1 or level > 100 or maxhp == 0 then return nil end
	local hp = r16(addr.hp)
	-- In battle the live HP is in the battle struct when the lead is the active Pokemon
	local inBattle = r8(addr.battle)
	if inBattle == 1 or inBattle == 2 then
		if r8(addr.activeSlot) == 0 then hp = r16(addr.battleHP) end
	end
	return { speciesId = r8(addr.mon1), level = level, hp = hp, maxhp = maxhp }
end

local function snapshot()
	local badges = popcount(r8(addr.badges))
	if addr.badges2 then badges = badges + popcount(r8(addr.badges2)) end
	local s = { lead = lead(), badges = badges, mapId = r8(addr.map) }
	if addr.mapGroup then s.mapGroup = r8(addr.mapGroup) end
	local hours = addr.hours16 and r16(addr.hours16) or r8(addr.hours)
	s.playtime = hours * 3600 + r8(addr.minutes) * 60 + r8(addr.seconds)
	return s
end

local function screenshot()
	if not session or not session.runs then return nil end
	local dest = string.format("%s/%s #%s death.png", session.runs, session.name, tostring(session.attempt))
	local ok = pcall(function() client.screenshot(dest) end)
	return ok and dest or nil
end

local function show(text, seconds)
	message, messageUntil = text, os.time() + (seconds or 4)
end

local function rollNewSeed()
	show("Rolling a new seed...", 30)
	gui.cleartext()
	gui.text(10, 10, message, "white", "black")
	emu.frameadvance()
	local cmd = string.format('""%s" "%s" roll %s"', session.python, session.launcher, session.profile)
	os.execute(cmd)
	loadSession()
	if session and session.rom then
		isOver, deadChecks, battleInfo, lastKey = false, 0, nil, ""
		client.openrom(session.rom)
		show("Attempt " .. tostring(session.attempt) .. " - good luck!", 5)
		emit("session", {})
	end
end

local function checkCombo()
	local pad = joypad.get() or {}
	local held = (pad.A or pad["P1 A"]) and (pad.B or pad["P1 B"]) and (pad.Start or pad["P1 Start"])
	if held then
		comboFrames = comboFrames + 1
		if comboFrames == 60 then rollNewSeed() end
	else
		comboFrames = 0
	end
end

local function tick()
	local snap = snapshot()
	local L = snap.lead

	-- Trainer battles: remember who we're fighting, log the result when it ends
	local mode = r8(addr.battle)
	if mode == 2 then
		battleInfo = battleInfo or { classId = r8(addr.class) }
		local sp = r8(addr.enemy)
		if sp > 0 then battleInfo.enemyId, battleInfo.enemyLevel = sp, r8(addr.enemyLevel) end
	elseif mode == 1 then
		battleInfo = battleInfo and battleInfo.wild and battleInfo or { wild = true }
		local sp = r8(addr.enemy)
		if sp > 0 then battleInfo.enemyId, battleInfo.enemyLevel = sp, r8(addr.enemyLevel) end
	end
	if lastBattle == 2 and mode == 0 and battleInfo and not battleInfo.wild then
		local data = snapshot()
		data.battle = battleInfo
		data.outcome = (L and L.hp > 0) and "won" or "lost"
		emit("battle_end", data)
		-- Gen 2 Ironmon is won by beating Red on Mt. Silver
		if session.gen == 2 and battleInfo.classId == 0x3F and L and L.hp > 0 and not isOver then
			isOver = true
			data.result = "won"
			data.screenshot = screenshot()
			emit("game_over", data)
			show("You beat Red! Ironmon complete!", 15)
		end
	end
	lastBattle = mode

	-- Gen 1 Ironmon is won on reaching the Hall of Fame
	if session.gen == 1 and snap.mapId == 0x76 and not isOver and L then
		isOver = true
		snap.result = "won"
		snap.screenshot = screenshot()
		emit("game_over", snap)
		show("Hall of Fame! Ironmon complete!", 15)
	end

	-- Death: lead Pokemon at 0 HP (checked twice in a row to ignore bank-switch glitches)
	if L and L.hp == 0 then deadChecks = deadChecks + 1 else deadChecks = 0 end
	if deadChecks == 2 and not isOver then
		isOver = true
		snap.result = "lost"
		snap.battle = battleInfo
		snap.screenshot = screenshot()
		emit("game_over", snap)
		show("Your Ironmon fainted. Hold J + K + Enter for a new seed.", 20)
	end

	local key = string.format("%s|%s|%s|%s|%s", L and L.speciesId or "", L and L.level or "", snap.badges, snap.mapGroup or "", snap.mapId)
	local now = os.time()
	if key ~= lastKey or now - lastStatusTime >= 60 then
		lastKey, lastStatusTime = key, now
		emit("status", snap)
	end
end

loadSession()
if session and addr then
	console.clear()
	print("[Ironmon Launcher] Tracking " .. session.name .. ", attempt " .. tostring(session.attempt))
	print("[Ironmon Launcher] Hold J + K + Enter (B + A + Start) for about a second to roll a new seed.")
	print("[Ironmon Launcher] Keep this Lua Console window open (minimize it); closing it stops tracking.")
	emit("session", {})
	show("Attempt " .. tostring(session.attempt) .. " - good luck!", 5)
end

local frame = 0
while true do
	if session and addr then
		frame = frame + 1
		checkCombo()
		if frame % 30 == 0 then
			local ok, err = pcall(tick)
			if not ok then print("[Ironmon Launcher] " .. tostring(err)) end
		end
		if message and os.time() <= messageUntil then
			gui.text(10, 10, message, "white", "black")
		elseif message then
			message = nil
			gui.cleartext()
		end
	end
	emu.frameadvance()
end
