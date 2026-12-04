"""Runs the BizHawk bridge script in a real Lua 5.4 (BizHawk's own lua54.dll) with a mocked BizHawk API."""
import ctypes, os

CANDIDATES = [
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "BizHawk", "dll", "lua54.dll"),
]


def find_lua():
    for p in CANDIDATES:
        p = os.path.abspath(p)
        if os.path.exists(p):
            try:
                lib = ctypes.CDLL(p)
            except OSError:
                continue
            lib.luaL_newstate.restype = ctypes.c_void_p
            lib.luaL_openlibs.argtypes = [ctypes.c_void_p]
            lib.luaL_loadstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            lib.lua_pcallk.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
            lib.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
            lib.lua_tolstring.restype = ctypes.c_char_p
            lib.lua_close.argtypes = [ctypes.c_void_p]
            return lib
    return None


MOCK = r'''
local WRAM_HEX, TITLE, FRAMES, HOLD, CFG, EXTRA = ...
local wram = {}
for i = 1, #WRAM_HEX, 2 do wram[#wram + 1] = tonumber(WRAM_HEX:sub(i, i + 1), 16) end
local frame = 0
memory = {
  getmemorydomainlist = function() return { "WRAM", "ROM", "System Bus" } end,
  read_bytes_as_array = function(addr, len, domain)
    if domain == "ROM" then   -- a made-up ROM: byte at a = (a * 7 + a // 0x4000) % 256, so banks differ
      ROM_READS = (ROM_READS or 0) + 1
      local t = {}
      for i = 1, len do local a = addr + i - 1; t[i] = (a * 7 + a // 0x4000) % 256 end
      return t
    end
    assert(domain == "WRAM", "expected WRAM domain, got " .. tostring(domain))
    local t = {}
    for i = 1, len do t[i] = wram[addr + i] end
    return t
  end,
  read_u8 = function(addr, domain)
    if domain == "ROM" then
      local i = addr - 0x134 + 1
      return (i >= 1 and i <= #TITLE) and TITLE:byte(i) or 0
    end
    return wram[addr + 1] or 0
  end,
}
joypad = { get = function() if HOLD then return { A = true, B = true, Start = true } end return {} end }
gui = { text = function() end, cleartext = function() end,
  drawText = function(x, y, s) DRAWN = DRAWN or {}; DRAWN[#DRAWN + 1] = s end,
  drawRectangle = function() end }
console = { clear = function() end }
client = { openrom = function(p) LOADED = p end, SetGameExtraPadding = function(l, t, r, b) PADDING = r end }
event = { onexit = function() end }
emu = { frameadvance = function() frame = frame + 1; if frame >= FRAMES then error("__done__", 0) end end }
local realdofile = dofile
dofile = function(p) if p:match("gen12_bridge_config%.lua$") then return CFG end return realdofile(p) end
print = function() end
FRAME = function() return frame end
if EXTRA and EXTRA ~= "" then assert(load(EXTRA))() end
'''


def run_bridge(lib, script, out_dir, wram, title, frames=60, hold_combo=False, extra_cfg="", extra_lua=""):
    """extra_cfg: more fields for the bridge config table; extra_lua: runs after the mock, to change parts of it.
    The save folder is out_dir unless extra_cfg sets saveram_dir, so no test touches a real BizHawk folder, and the
    bindings file is out_dir/bindings.json, so the real launcher's combo never leaks in."""
    L = lib.luaL_newstate()
    lib.luaL_openlibs(L)
    try:
        def q(s):
            return '"' + s.replace("\\", "/") + '"'
        cfg = ("{ dump = %s, requests = %s, overlay = %s, load = %s, every = 15, saveram_dir = %s, bindings = %s, "
               "panel = %s, romdata = %s%s }") % (
            q(os.path.join(out_dir, "wram.bin")), q(os.path.join(out_dir, "requests.jsonl")), q(os.path.join(out_dir, "overlay.txt")),
            q(os.path.join(out_dir, "load_rom.txt")), q(out_dir), q(os.path.join(out_dir, "bindings.json")),
            q(os.path.join(out_dir, "panel.txt")), q(os.path.join(out_dir, "romdata.bin")),
            (", " + extra_cfg) if extra_cfg else "")
        driver = (
            "local mock = load([==[" + MOCK + "]==])\n"
            f"mock('{bytes(wram).hex()}', '{title.decode()}', {frames}, {'true' if hold_combo else 'false'}, {cfg}, [==[{extra_lua}]==])\n"
            f"local ok, err = pcall(dofile, {q(script)})\n"
            "if not ok and err ~= '__done__' then error(err, 0) end\n"
        )
        if lib.luaL_loadstring(L, driver.encode()) != 0:
            return "load error: " + lib.lua_tolstring(L, -1, None).decode()
        if lib.lua_pcallk(L, 0, 0, 0, None, None) != 0:
            return "runtime error: " + lib.lua_tolstring(L, -1, None).decode()
        return "done"
    finally:
        lib.lua_close(L)
