"""Runs Lua test scripts in BizHawk's own Lua 5.4 (BizHawk/dll/lua54.dll) through ctypes."""
import ctypes, os

HERE = os.path.dirname(os.path.abspath(__file__))
LUA_DLL = os.path.normpath(os.path.join(HERE, "..", "..", "..", "BizHawk", "dll", "lua54.dll"))
_lib = None


def lua():
    """The Lua library, or None when BizHawk's lua54.dll isn't available."""
    global _lib
    if _lib is None and os.path.exists(LUA_DLL):
        try:
            lib = ctypes.CDLL(LUA_DLL)
        except OSError:
            return None
        lib.luaL_newstate.restype = ctypes.c_void_p
        lib.luaL_openlibs.argtypes = [ctypes.c_void_p]
        lib.luaL_loadstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.lua_pcallk.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
        lib.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        lib.lua_tolstring.restype = ctypes.c_char_p
        lib.lua_close.argtypes = [ctypes.c_void_p]
        _lib = lib
    return _lib


def run(script_path, *args):
    """Runs a Lua file with string arguments (`...`). Returns (ok, message)."""
    lib = lua()
    L = lib.luaL_newstate()
    lib.luaL_openlibs(L)
    try:
        def q(s):
            return "[==[" + str(s) + "]==]"
        driver = "local f = assert(loadfile(%s))\nreturn f(%s)" % (q(script_path.replace("\\", "/")), ", ".join(q(a) for a in args))
        if lib.luaL_loadstring(L, driver.encode()) != 0:
            return False, "load error: " + lib.lua_tolstring(L, -1, None).decode()
        if lib.lua_pcallk(L, 0, 1, 0, None, None) != 0:
            return False, lib.lua_tolstring(L, -1, None).decode()
        out = lib.lua_tolstring(L, -1, None)
        return True, out.decode() if out else ""
    finally:
        lib.lua_close(L)
