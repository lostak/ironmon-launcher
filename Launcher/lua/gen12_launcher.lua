-- Ironmon Launcher: runs the Gen 1/2 tracking bridge (modules/gen12) and adds the launcher's
-- speed and screenshot buttons. The launcher writes gen12_launcher_config.lua next to this file.
local here = debug.getinfo(1, "S").source:match("^@(.*[/\])") or ""
local ok, cfg = pcall(dofile, here .. "gen12_launcher_config.lua")
if not ok or type(cfg) ~= "table" then
	console.log("Ironmon Launcher: gen12_launcher_config.lua is missing; start the game from the launcher.")
	return
end

local lastId = nil
local function readCommand()
	local f = io.open(cfg.commands or "", "r")
	if not f then return nil end
	local line = f:read("*l")
	f:close()
	if not line then return nil end
	return line:match("^(%S+)%s+(%S+)%s*(%S*)")
end
lastId = select(1, readCommand())  -- don't replay an old command

local frame = 0
event.onframeend(function()
	frame = frame + 1
	if frame % 20 ~= 0 then return end
	local id, cmd, arg = readCommand()
	if not id or id == lastId then return end
	lastId = id
	if cmd == "speed" then
		local pct = tonumber(arg)
		if pct and pct >= 1 and pct <= 6400 then pcall(client.speedmode, math.floor(pct)) end
	elseif cmd == "screenshot" then
		pcall(function() client.screenshot((cfg.runs or ".") .. "/" .. os.date("%Y%m%d-%H%M%S") .. ".png") end)
	end
end, "ironmon_launcher_commands")

dofile(cfg.bridge)
