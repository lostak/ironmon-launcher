"""Runs Lua code in BizHawk's own Lua 5.4 (BizHawk\\dll\\lua54.dll, loaded with ctypes): the same Lua the Tracker
extensions run in. No Lua install needed. find_lua() returns None when no BizHawk is present."""
import ctypes, os

HERE = os.path.dirname(os.path.abspath(__file__))
CANDIDATES = [os.path.join(HERE, "..", "..", "..", "BizHawk", "dll", "lua54.dll")]


def find_lua():
    for p in CANDIDATES:
        p = os.path.abspath(p)
        if not os.path.exists(p):
            continue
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


def run(lib, code):
    """Runs a chunk; returns ("ok", returned string) or ("error", message)."""
    L = lib.luaL_newstate()
    lib.luaL_openlibs(L)
    try:
        if lib.luaL_loadstring(L, code.encode("utf-8")) != 0:
            return "error", "load: " + lib.lua_tolstring(L, -1, None).decode("utf-8", "replace")
        if lib.lua_pcallk(L, 0, 1, 0, None, None) != 0:
            return "error", lib.lua_tolstring(L, -1, None).decode("utf-8", "replace")
        out = lib.lua_tolstring(L, -1, None)
        return "ok", (out or b"").decode("utf-8", "replace")
    finally:
        lib.lua_close(L)
