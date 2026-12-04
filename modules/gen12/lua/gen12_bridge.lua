-- gen12_bridge.lua: BizHawk side of the Gen 1/2 Ironmon tracking module.
--
-- It does no game logic. Several times a second it copies Game Boy work RAM (C000-DFFF, 8 KB) into a
-- snapshot file that the Python tracker (modules/gen12/gen12) decodes. It also:
--   * reports a held J+K+Enter (B + A + Start) as a "roll" request, for the app to load a new seed
--   * shows a line of text on screen that the app can set (overlay file)
--
-- Works on Gambatte, SameBoy and GBHawk cores (BizHawk 2.8+, Lua 5.1 or 5.4).
--
-- Config: an optional file gen12_bridge_config.lua next to this script that returns a table:
--   return { dump = "C:/.../wram.bin", requests = "C:/.../requests.jsonl", overlay = "C:/.../overlay.txt",
--            load = "C:/.../load_rom.txt", every = 15, roll_command = nil }
-- The app can make BizHawk open a ROM (e.g. a fresh seed) by writing its full path into the load file;
-- the bridge picks it up within a second, deletes the file and calls client.openrom.
-- Anything left out uses the defaults below (files in modules/gen12/runtime/).

local here = (debug.getinfo(1, "S").source or ""):gsub("^@", ""):match("^(.*[\\/])") or ""
local runtime = here .. "..\\runtime\\"

local cfg = { dump = runtime .. "wram.bin", requests = runtime .. "requests.jsonl", overlay = runtime .. "overlay.txt",
	load = runtime .. "load_rom.txt", every = 15, roll_command = nil }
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

local function checkCombo()
	local pad = joypad.get() or {}
	local function down(k) return pad[k] or pad["P1 " .. k] end
	if down("A") and down("B") and down("Start") then
		comboFrames = comboFrames + 1
		if comboFrames == 60 then
			appendRequest("roll")
			if cfg.roll_command then os.execute(cfg.roll_command) end
		end
	else
		comboFrames = 0
	end
end

local function checkLoad()
	local f = io.open(cfg.load, "r")
	if not f then return end
	local path = f:read("*l")
	f:close()
	os.remove(cfg.load)
	if path and path ~= "" then
		appendRequest("loading")
		client.openrom(path)
		title = romTitle()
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

-- ------------------------------------------------------------- main loop
pickDomain()
normalise()
title = romTitle()
console.clear()
print("[gen12] Ironmon Gen 1/2 bridge: " .. title .. " via " .. domain)
print("[gen12] Snapshot file: " .. cfg.dump)
print("[gen12] Hold J + K + Enter (B + A + Start) for about a second to ask for a new seed.")
appendRequest("bridge_started")

event.onexit(function() appendRequest("bridge_stopped") end)

while true do
	frameNo = frameNo + 1
	if frameNo % 300 == 0 then
		pcall(function() title = romTitle() end)  -- a new seed may have been loaded
	end
	if frameNo % cfg.every == 0 then
		local ok, err = pcall(writeDump)
		if not ok then print("[gen12] " .. tostring(err)) end
	end
	checkCombo()
	drawOverlay()
	emu.frameadvance()
end
