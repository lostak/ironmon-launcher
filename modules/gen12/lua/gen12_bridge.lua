-- gen12_bridge.lua: BizHawk side of the Gen 1/2 Ironmon tracking module.
--
-- It does no game logic. Several times a second it copies Game Boy work RAM (C000-DFFF, 8 KB) into a
-- snapshot file that the Python tracker (modules/gen12/gen12) decodes. It also:
--   * reports the new-seed combo, held for a second, as a "roll" request, for the app to load a new seed.
--     The combo is the one picked in the launcher ("combo" in Launcher/data/bindings.json, re-read every
--     few seconds); A + B + Start when there is none, or when it uses buttons a Game Boy doesn't have.
--   * shows a line of text on screen that the app can set (overlay file)
--   * keeps the in-game save safe: BizHawk only writes SaveRAM to disk when the ROM closes, so a crash or
--     a hard kill would lose every in-game save since. The bridge watches cartridge RAM and, once a change
--     has settled for a second, asks BizHawk to write it (client.saveram).
--   * shows an info panel beside the game (like the Gen 3 Ironmon Tracker): the Python side writes panel.txt
--     (gen12/panel.py) and the bridge widens the screen and draws it. For it the bridge also copies the ROM banks
--     that hold the move, base-stat, evolution and type tables to romdata.bin once per loaded ROM.
--   * gives each new seed a blank save: seeds reuse one ROM file name, so before opening the new one it
--     closes the old ROM (BizHawk writes its save), and moves that save aside. Nothing is ever deleted:
--     the last save becomes <name>.SaveRAM.previous and an older .previous gets a date stamp.
--
-- Works on Gambatte, SameBoy and GBHawk cores (BizHawk 2.8+, Lua 5.1 or 5.4).
--
-- Config: an optional file gen12_bridge_config.lua next to this script that returns a table:
--   return { dump = "C:/.../wram.bin", requests = "C:/.../requests.jsonl", overlay = "C:/.../overlay.txt",
--            load = "C:/.../load_rom.txt", every = 15, roll_command = nil,
--            saveram_dir = "C:/.../BizHawk/Gameboy/SaveRAM", flush_every = 60,
--            bindings = "C:/.../Launcher/data/bindings.json", combo = nil }   -- combo = {"A", "B", "Select"} fixes it
-- The app can make BizHawk open a ROM (e.g. a fresh seed) by writing its full path into the load file;
-- the bridge picks it up within a second, deletes the file and opens it with a blank save. A second line
-- "keep" opens it with its existing save instead (e.g. to continue a run).
-- Anything left out uses the defaults below (files in modules/gen12/runtime/).

local here = (debug.getinfo(1, "S").source or ""):gsub("^@", ""):match("^(.*[\\/])") or ""
local runtime = here .. "..\\runtime\\"

local cfg = { dump = runtime .. "wram.bin", requests = runtime .. "requests.jsonl", overlay = runtime .. "overlay.txt",
	load = runtime .. "load_rom.txt", every = 15, roll_command = nil,
	-- BizHawk's Game Boy save folder (GB_GBC_SGB: ./Gameboy/SaveRAM) in the usual Ironmon layout
	saveram_dir = here .. "../../../BizHawk/Gameboy/SaveRAM/", flush_every = 60, flush_fallback = 1800,
	-- the launcher's control bindings; its "combo" is the new-seed combo
	bindings = here .. "../../../Launcher/data/bindings.json", combo = nil,
	-- info panel beside the game (panel = false turns it off) and the ROM tables it needs
	panel = runtime .. "panel.txt", romdata = runtime .. "romdata.bin" }
do
	local ok, user = pcall(dofile, here .. "gen12_bridge_config.lua")
	if ok and type(user) == "table" then
		for k, v in pairs(user) do cfg[k] = v end
	end
end

local WRAM_SIZE = 0x2000
local unpack = table.unpack or unpack

-- ------------------------------------------------------------- memory domain
local domain, base = nil, 0
local function pickDomain()
	local names = {}
	for _, n in ipairs(memory.getmemorydomainlist()) do names[n] = true end
	for _, n in ipairs({ "WRAM", "Main RAM", "Work RAM" }) do
		if names[n] then domain, base = n, 0; return end
	end
	-- Last resort: the CPU bus. D000-DFFF then shows whatever WRAM bank is mapped, which is bank 1
	-- for nearly all of the game, and the tracker discards frames that don't decode.
	domain, base = "System Bus", 0xC000
end

local function readBlock(addr, len)
	if memory.read_bytes_as_array then
		return memory.read_bytes_as_array(base + addr, len, domain)
	end
	local t = {}
	for i = 0, len - 1 do t[i + 1] = memory.read_u8(base + addr + i, domain) end
	return t
end

local function romTitle()
	local ok, bytes = pcall(function()
		local t = {}
		for i = 0, 15 do t[i + 1] = memory.read_u8(0x134 + i, "ROM") end
		return t
	end)
	if not ok then
		bytes = {}
		for i = 0, 15 do bytes[i + 1] = memory.read_u8(0x134 + i, "System Bus") end
	end
	local s = {}
	for i = 1, 16 do
		local b = bytes[i]
		if b == 0 then break end
		s[#s + 1] = string.char(b)
	end
	return table.concat(s)
end

-- ------------------------------------------------------------- snapshot file
local function u32le(n)
	return string.char(n % 256, math.floor(n / 256) % 256, math.floor(n / 65536) % 256, math.floor(n / 16777216) % 256)
end

local title = ""
local frameNo = 0

local function writeDump()
	local arr = readBlock(0, WRAM_SIZE)
	local parts = { "G12W", string.char(1), u32le(frameNo % 4294967296), (title .. string.rep("\0", 16)):sub(1, 16) }
	-- string.char has an argument limit, so convert in chunks
	local i = 1
	while i <= WRAM_SIZE do
		local j = math.min(i + 1023, WRAM_SIZE)
		local chunk = {}
		for k = i, j do chunk[#chunk + 1] = arr[k] or 0 end
		parts[#parts + 1] = string.char(unpack(chunk))
		i = j + 1
	end
	local tmp = cfg.dump .. ".tmp"
	local f = io.open(tmp, "wb")
	if not f then return false end
	f:write(table.concat(parts))
	f:close()
	os.remove(cfg.dump)
	os.rename(tmp, cfg.dump)
	return true
end

-- read_bytes_as_array is 0-based in some versions; detect once so the chunk loop above reads correctly
local function normalise()
	if not memory.read_bytes_as_array then return end
	local probe = memory.read_bytes_as_array(base, 2, domain)
	if probe[0] ~= nil and probe[2] == nil then
		local old = readBlock
		readBlock = function(addr, len)
			local a = old(addr, len)
			local t = {}
			for k = 0, len - 1 do t[k + 1] = a[k] end
			return t
		end
	end
end

-- ------------------------------------------------------------- roll combo and overlay
local comboFrames = 0
local function appendRequest(kind)
	local f = io.open(cfg.requests, "a")
	if f then
		f:write(string.format('{"type":"%s","t":%d,"title":"%s"}\n', kind, os.time(), title))
		f:close()
	end
end

local DEFAULT_COMBO = { "A", "B", "Start" }
local GB_BUTTONS = { A = true, B = true, Start = true, Select = true, Up = true, Down = true, Left = true, Right = true }

-- A combo the bridge can use: 2 to 4 different Game Boy buttons, or nil.
local function validCombo(list)
	if type(list) ~= "table" or #list < 2 or #list > 4 then return nil end
	local seen = {}
	for _, b in ipairs(list) do
		if not GB_BUTTONS[b] or seen[b] then return nil end
		seen[b] = true
	end
	return list
end

-- The "combo" list from bindings.json, read without a JSON library: only that one array of names is needed.
local function readBindingsCombo(path)
	local f = path and io.open(path, "rb")
	if not f then return nil end
	local text = f:read("*a") or ""
	f:close()
	local arr = text:match('"combo"%s*:%s*(%b[])')
	if not arr then return nil end
	local out = {}
	for name in arr:gmatch('"([^"]*)"') do table.insert(out, name) end
	return out
end

local combo, comboAge = DEFAULT_COMBO, nil
local function currentCombo()       -- called once a frame
	if comboAge == nil or comboAge >= 300 then   -- re-read every ~5 s, so a rebind applies without a restart
		comboAge = 0
		combo = validCombo(cfg.combo) or validCombo(readBindingsCombo(cfg.bindings)) or DEFAULT_COMBO
	end
	comboAge = comboAge + 1
	return combo
end

local function checkCombo()
	local pad = joypad.get() or {}
	local function down(k) return pad[k] or pad["P1 " .. k] end
	local held = true
	for _, b in ipairs(currentCombo()) do
		if not down(b) then held = false break end
	end
	if held then
		comboFrames = comboFrames + 1
		if comboFrames == 60 then
			appendRequest("roll")
			if cfg.roll_command then os.execute(cfg.roll_command) end
		end
	else
		comboFrames = 0
	end
end

-- ------------------------------------------------------------- saves
local function exists(p)
	local f = io.open(p, "rb")
	if f then f:close() return true end
	return false
end

local function saveRamPath(romPath)
	local name = tostring(romPath or ""):match("([^/\\]+)%.[^./\\]+$")
	if not name or not cfg.saveram_dir then return nil end
	local dir = cfg.saveram_dir
	if not dir:match("[/\\]$") then dir = dir .. "/" end
	return dir .. name .. ".SaveRAM"
end

-- Moves <rom>.SaveRAM to .previous; an older .previous keeps a date-stamped name. Never deletes a save.
local function moveSaveAside(romPath)
	local p = saveRamPath(romPath)
	if not p or not exists(p) then return nil end
	local prev = p .. ".previous"
	if exists(prev) then
		local stamp = os.date("%Y%m%d-%H%M%S")
		local old, n = prev .. "-" .. stamp, 1
		while exists(old) do n = n + 1; old = prev .. "-" .. stamp .. "-" .. n end
		os.rename(prev, old)
	end
	os.rename(p, prev)
	return prev
end

local sramDomain, sramSize = nil, 0
local function pickSram()
	sramDomain, sramSize = nil, 0
	local ok, list = pcall(memory.getmemorydomainlist)
	if not ok or type(list) ~= "table" then return end
	local names = {}
	for _, n in ipairs(list) do names[n] = true end
	for _, n in ipairs({ "CartRAM", "Cart RAM", "SRAM", "SaveRAM" }) do
		if names[n] then
			local okSize, size = pcall(memory.getmemorydomainsize, n)
			sramDomain, sramSize = n, (okSize and tonumber(size)) or 0x8000
			return
		end
	end
end

local function sramHash()
	local arr
	if memory.read_bytes_as_array then
		arr = memory.read_bytes_as_array(0, sramSize, sramDomain)
	else
		arr = {}
		for i = 0, sramSize - 1 do arr[i + 1] = memory.read_u8(i, sramDomain) end
	end
	local a, b = 1, 0
	for i = 0, sramSize do                    -- covers 0- and 1-based arrays alike
		local v = arr[i]
		if v then a = (a + v) % 65521; b = (b + a) % 65521 end
	end
	return b * 65536 + a
end

-- Writes cartridge RAM to the .SaveRAM file once a change has held still for one check (so a save the game
-- is still writing isn't caught halfway). Without a cart RAM domain it flushes every flush_fallback frames.
local lastSample, flushedHash = nil, nil
local function resetFlush()
	lastSample, flushedHash = nil, nil
	pickSram()
end

local function flushSave()
	if not client.saveram then return end
	client.saveram()
	appendRequest("saved")
end

local function checkFlush()
	if sramDomain then
		if frameNo % cfg.flush_every ~= 0 then return end
		local h = sramHash()
		if flushedHash == nil then flushedHash, lastSample = h, h return end
		if h ~= lastSample then lastSample = h return end
		if h ~= flushedHash then
			flushSave()
			flushedHash = h
		end
	elseif cfg.flush_fallback and cfg.flush_fallback > 0 and frameNo % cfg.flush_fallback == 0 then
		flushSave()
	end
end

local function checkLoad()
	local f = io.open(cfg.load, "r")
	if not f then return end
	local path = f:read("*l")
	local mode = f:read("*l")
	f:close()
	os.remove(cfg.load)
	if path and path ~= "" then
		appendRequest("loading")
		if client.closerom then pcall(client.closerom) end   -- BizHawk writes the old ROM's save here
		if mode ~= "keep" then pcall(moveSaveAside, path) end
		client.openrom(path)
		title = romTitle()
		resetFlush()
		pcall(dumpRomTables, true)
	end
end

local overlayText, overlayChecked = nil, 0
local function drawOverlay()
	local now = os.time()
	if now ~= overlayChecked then
		overlayChecked = now
		pcall(checkLoad)
		local f = io.open(cfg.overlay, "r")
		if f then
			overlayText = f:read("*l")
			f:close()
		else
			overlayText = nil
		end
	end
	if overlayText and overlayText ~= "" then
		gui.text(4, 4, overlayText, "white", "black")
	end
end

-- ------------------------------------------------------------- ROM tables for the info panel
-- Banks with the move, base-stat, evolution and type tables (gen12/romdata.py ROM_BANKS; pret symbol files)
local ROM_BANKS = { [1] = { 0x01, 0x0E, 0x0F }, [2] = { 0x0D, 0x10, 0x14 } }
local function titleGen(t)
	if t:find("^POKEMON RED") or t:find("^POKEMON BLUE") or t:find("^POKEMON YELLOW") then return 1 end
	if t:find("^POKEMON_GLD") or t:find("^POKEMON_SLV") or t:find("^PM_CRYSTAL") then return 2 end
	return nil
end

local function readRom(addr, len)
	local a = memory.read_bytes_as_array(addr, len, "ROM")
	if a[0] ~= nil then   -- 0-based in some BizHawk versions
		local t = {}
		for k = 0, len - 1 do t[k + 1] = a[k] end
		return t
	end
	return a
end

local function bytesToString(arr, len)
	local parts, i = {}, 1
	while i <= len do
		local j = math.min(i + 1023, len)
		local chunk = {}
		for k = i, j do chunk[#chunk + 1] = arr[k] or 0 end
		parts[#parts + 1] = string.char(unpack(chunk))
		i = j + 1
	end
	return table.concat(parts)
end

local romKey = nil
local function currentRomKey()
	if gameinfo and gameinfo.getromhash then
		local ok, h = pcall(gameinfo.getromhash)
		if ok and h and h ~= "" then return title .. "|" .. h end
	end
	return title
end

-- Writes romdata.bin when the loaded ROM changed (force: always)
local function dumpRomTables(force)
	if not cfg.romdata or not memory.read_bytes_as_array then return false end
	local key = currentRomKey()
	if not force and key == romKey then return false end
	local gen = titleGen(title)
	if not gen then return false end
	local parts = { "G12R", string.char(1), string.char(#ROM_BANKS[gen]) }
	for _, bank in ipairs(ROM_BANKS[gen]) do
		parts[#parts + 1] = string.char(bank)
		parts[#parts + 1] = bytesToString(readRom(bank * 0x4000, 0x4000), 0x4000)
	end
	local tmp = cfg.romdata .. ".tmp"
	local f = io.open(tmp, "wb")
	if not f then return false end
	f:write(table.concat(parts))
	f:close()
	os.remove(cfg.romdata)
	os.rename(tmp, cfg.romdata)
	romKey = key
	return true
end

-- ------------------------------------------------------------- info panel
local GB_W = 160
local panelItems, panelW, panelH, panelBg, panelBorder, padded = nil, 0, 0, nil, nil, false
local function color(hex)
	return 0xFF000000 + (tonumber(hex or "", 16) or 0xFFFFFF)
end

local function readPanel()
	local f = cfg.panel and io.open(cfg.panel, "r")
	if not f then panelItems = nil return end
	local items, head = {}, nil
	for line in f:lines() do
		local p = {}
		for field in (line .. "|"):gmatch("(.-)|") do p[#p + 1] = field end
		if p[1] == "G12P" then
			head = p
		elseif p[1] == "T" and #p >= 5 then
			items[#items + 1] = { "T", tonumber(p[2]) or 0, tonumber(p[3]) or 0, color(p[4]), table.concat(p, "|", 5) }
		elseif p[1] == "R" and #p >= 6 then
			items[#items + 1] = { "R", tonumber(p[2]) or 0, tonumber(p[3]) or 0, tonumber(p[4]) or 0, tonumber(p[5]) or 0, color(p[6]) }
		end
	end
	f:close()
	if not head then panelItems = nil return end
	panelW, panelH = tonumber(head[3]) or 150, tonumber(head[4]) or 144
	panelBg, panelBorder = color(head[5]), color(head[6])
	panelItems = items
end

local function drawPanel()
	if not panelItems then
		if padded then client.SetGameExtraPadding(0, 0, 0, 0); padded = false end
		return
	end
	if not padded then client.SetGameExtraPadding(0, 0, panelW, 0); padded = true end
	gui.drawRectangle(GB_W, 0, panelW - 1, panelH - 1, panelBorder, panelBg)
	for _, it in ipairs(panelItems) do
		if it[1] == "T" then
			gui.drawText(GB_W + it[2], it[3], it[5], it[4], nil, 9, "Franklin Gothic Medium")
		elseif it[4] > 0 and it[5] > 0 then
			gui.drawRectangle(GB_W + it[2], it[3], it[4] - 1, it[5] - 1, it[6], it[6])
		end
	end
end

-- ------------------------------------------------------------- main loop
pickDomain()
normalise()
pickSram()
title = romTitle()
console.clear()
print("[gen12] Ironmon Gen 1/2 bridge: " .. title .. " via " .. domain)
print("[gen12] Snapshot file: " .. cfg.dump)
print("[gen12] Hold the new-seed combo for about a second to ask for a new seed.")
pcall(dumpRomTables, true)
appendRequest("bridge_started")

event.onexit(function()
	appendRequest("bridge_stopped")
	if padded then pcall(client.SetGameExtraPadding, 0, 0, 0, 0) end
end)

while true do
	frameNo = frameNo + 1
	if frameNo % 300 == 0 then
		pcall(function() title = romTitle() end)  -- a new seed may have been loaded
		pcall(dumpRomTables, false)
	end
	if frameNo % cfg.every == 0 then
		local ok, err = pcall(writeDump)
		if not ok then print("[gen12] " .. tostring(err)) end
	end
	local okFlush, errFlush = pcall(checkFlush)
	if not okFlush then print("[gen12] save flush: " .. tostring(errFlush)) end
	checkCombo()
	drawOverlay()
	if cfg.panel and frameNo % 10 == 0 then
		pcall(readPanel)
		local okPanel, errPanel = pcall(drawPanel)
		if not okPanel then print("[gen12] panel: " .. tostring(errPanel)) end
	end
	emu.frameadvance()
end
