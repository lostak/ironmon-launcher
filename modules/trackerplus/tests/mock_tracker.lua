-- A small stand-in for the Ironmon Tracker globals the Tracker Plus extensions use, so they can be loaded and
-- driven outside BizHawk. Only what the extensions touch is here; tests set the values they need.
local TMP = ...

DRAWN = {}       -- every Drawing.drawText call: { x, y, text }
SAVED = {}       -- TrackerAPI.saveExtensionSetting calls
EXT_SETTINGS = {}

Main = { IsOnBizhawk = function() return true end }
Constants = {
	SCREEN = { HEIGHT = 160, WIDTH = 240, RIGHT_GAP = 150, MARGIN = 5, LINESPACING = 11 },
	ButtonTypes = { FULL_BORDER = 1, NO_BORDER = 2, IMAGE = 5 },
}
Theme = { COLORS = setmetatable({}, { __index = function(_, k) return 0xFF000000 end }) }
Utils = { calcShadowColor = function(c) return c end,
	getbits = function(v, start, n) return (v >> start) & ((1 << n) - 1) end }
Drawing = {
	drawText = function(x, y, text) table.insert(DRAWN, { x = x, y = y, text = text }) end,
	drawButton = function() end,
	drawBackgroundAndMargins = function() end,
	createUIElementBackButton = function(fn) return { onClick = fn } end,
}
gui = { defaultTextBackground = function() end, drawRectangle = function() end, drawLine = function() end }
Input = { checkButtonsClicked = function() end }
FileManager = {
	Folders = { Custom = "extensions" },
	slash = "/",
	prependDir = function(p) return TMP .. "/" .. p end,
}
Options = { FILES = { ["Settings File"] = "" } }
GameSettings = { game = 2, versiongroup = 1 }

TrackerScreen = { CarouselItems = {}, carouselIndex = 1 }
for i = 1, 8 do TrackerScreen.CarouselItems[i] = { type = i, canShow = function() return true end } end
Program = { currentScreen = TrackerScreen }
function Program.changeScreenView(s) Program.currentScreen = s end
function Program.redraw() end

Battle = { isViewingOwn = true, Combatants = { LeftOther = 1 } }
IN_BATTLE = false
function Battle.inActiveBattle() return IN_BATTLE end

DEFEATED = {}
BADGES = { false, false, false, false, false, false, false, false }
OUTCOME = 0
OPPONENT = 0
TRAINER_INFO = {}
TRAINER_GAME = {}
TrackerAPI = {
	hasDefeatedTrainer = function(id) return DEFEATED[id] == true end,
	hasGameStarted = function() return true end,
	getBadgeList = function() local t = {} for i = 1, 8 do t[i] = BADGES[i] end return t end,
	getBattleOutcome = function() return OUTCOME end,
	getOpponentTrainerId = function() return OPPONENT end,
	getTrainerGameData = function(id) return TRAINER_GAME[id] or {} end,
	getExtensionSetting = function(ext, key) return EXT_SETTINGS[key] end,
	saveExtensionSetting = function(ext, key, value) SAVED[key] = value end,
	getMapId = function() return MAP_ID end,
}
MAP_ID = 0
TrainerData = { getTrainerInfo = function(id) return TRAINER_INFO[id] or {} end }

PARTY = {}       -- own party by slot
ENEMY = {}
Tracker = { Data = { romHash = "abc", trainerID = 0, playtime = 0 } }
function Tracker.getPokemon(slot, isOwn)
	if isOwn then return PARTY[slot] end
	return ENEMY[slot]
end

PokemonData = { Pokemon = {} }
HIDDEN_POWERS = {}   -- personality -> marked Hidden Power type
MoveData = {
	Categories = { NONE = "None", PHYSICAL = "Physical", SPECIAL = "Special", STATUS = "Status" },
	HIDDEN_POWER_NOT_SET = "unknown",
	Moves = {},       -- tests add { id, name, type, power, category } by numeric id
}
function MoveData.isValid(id) return MoveData.Moves[id] ~= nil end
function Tracker.getHiddenPowerType(p) return HIDDEN_POWERS[(p or {}).personality or 0] or "unknown" end
function PokemonData.isValid(id) return PokemonData.Pokemon[id] ~= nil end
function PokemonData.getAbilityId(id, num)
	local mon = PokemonData.Pokemon[id]
	if num == nil or not mon then return 0 end
	return (mon.abilities or {})[num + 1] or 0
end
AbilityData = { Abilities = { [22] = { id = 22, name = "Intimidate" }, [14] = { id = 14, name = "Compound Eyes" },
	[200] = { id = 200, name = "Made Up" } } }
SETTINGS_SAVED = 0
Main.SaveSettings = function() SETTINGS_SAVED = SETTINGS_SAVED + 1 end

function loadExtension(path)
	local chunk = assert(loadfile(path))
	local factory = chunk()
	return factory()
end
