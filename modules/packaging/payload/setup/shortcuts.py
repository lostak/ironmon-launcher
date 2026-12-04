"""Makes "Ironmon Launcher" shortcuts (Start menu, optionally the desktop) for this copy of the app.

Each shortcut runs the launcher with pythonw, uses the app's icon (Launcher\\assets\\icon.ico) and carries the
AppUserModelID "Ironmon.Launcher", the same ID the launcher's window sets, so a pinned shortcut and the running
window share ONE taskbar icon. Python standard library only (ctypes COM), Windows only.

  python setup/shortcuts.py [--desktop] [--no-start-menu] [--root DIR]
"""
import argparse, ctypes, os, sys
from ctypes import wintypes

APP_ID = "Ironmon.Launcher"
NAME = "Ironmon Launcher"
HERE = os.path.dirname(os.path.abspath(__file__))


class GUID(ctypes.Structure):
    _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]

    def __init__(self, s):
        s = s.strip("{}").replace("-", "")
        b = bytes.fromhex(s[16:])
        super().__init__(int(s[:8], 16), int(s[8:12], 16), int(s[12:16], 16), (ctypes.c_ubyte * 8)(*b))


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("p", ctypes.c_void_p), ("pad", ctypes.c_void_p)]


CLSID_ShellLink = "00021401-0000-0000-C000-000000000046"
IID_IShellLinkW = "000214F9-0000-0000-C000-000000000046"
IID_IPersistFile = "0000010B-0000-0000-C000-000000000046"
IID_IPropertyStore = "886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"
PKEY_AppUserModel_ID = ("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3", 5)
VT_LPWSTR = 31
GPS_DEFAULT = 0


def _call(obj, index, *args, argtypes=()):
    """Calls method `index` of a COM interface pointer; raises on a failed HRESULT."""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(vtbl[index])
    return fn(obj, *args)


def _release(obj):
    if obj:
        _call(obj, 2)


def _qi(obj, iid):
    out = ctypes.c_void_p()
    _call(obj, 0, ctypes.byref(GUID(iid)), ctypes.byref(out), argtypes=(ctypes.c_void_p, ctypes.c_void_p))
    return out


def _init_com():
    ctypes.windll.ole32.CoInitialize(None)      # S_FALSE when already initialised is fine


def create(lnk, target, args, workdir, icon, app_id=APP_ID, description=NAME):
    """Writes the shortcut file lnk."""
    _init_com()
    link = ctypes.c_void_p()
    hr = ctypes.windll.ole32.CoCreateInstance(ctypes.byref(GUID(CLSID_ShellLink)), None, 1,
                                              ctypes.byref(GUID(IID_IShellLinkW)), ctypes.byref(link))
    if hr != 0:
        raise OSError(f"CoCreateInstance(ShellLink) failed: {hr:#x}")
    store = pf = None
    try:
        w = (wintypes.LPCWSTR,)
        _call(link, 20, target, argtypes=w)                         # SetPath
        _call(link, 11, args, argtypes=w)                           # SetArguments
        _call(link, 9, workdir, argtypes=w)                         # SetWorkingDirectory
        _call(link, 7, description, argtypes=w)                     # SetDescription
        _call(link, 17, icon, 0, argtypes=(wintypes.LPCWSTR, ctypes.c_int))   # SetIconLocation
        store = _qi(link, IID_IPropertyStore)
        key = PROPERTYKEY(GUID(PKEY_AppUserModel_ID[0]), PKEY_AppUserModel_ID[1])
        buf = ctypes.create_unicode_buffer(app_id)
        pv = PROPVARIANT(vt=VT_LPWSTR, p=ctypes.cast(buf, ctypes.c_void_p).value)
        _call(store, 6, ctypes.byref(key), ctypes.byref(pv), argtypes=(ctypes.c_void_p, ctypes.c_void_p))  # SetValue
        _call(store, 7)                                             # Commit
        pf = _qi(link, IID_IPersistFile)
        os.makedirs(os.path.dirname(os.path.abspath(lnk)), exist_ok=True)
        _call(pf, 6, os.path.abspath(lnk), True, argtypes=(wintypes.LPCWSTR, wintypes.BOOL))      # Save
    finally:
        _release(pf)
        _release(store)
        _release(link)
    return lnk


def read(lnk):
    """{'app_id', 'icon', 'target', 'args'} of an existing shortcut (used by the tests)."""
    _init_com()
    link = ctypes.c_void_p()
    hr = ctypes.windll.ole32.CoCreateInstance(ctypes.byref(GUID(CLSID_ShellLink)), None, 1,
                                              ctypes.byref(GUID(IID_IShellLinkW)), ctypes.byref(link))
    if hr != 0:
        raise OSError(f"CoCreateInstance(ShellLink) failed: {hr:#x}")
    pf = store = None
    try:
        pf = _qi(link, IID_IPersistFile)
        _call(pf, 5, os.path.abspath(lnk), 0, argtypes=(wintypes.LPCWSTR, wintypes.DWORD))       # Load
        n = 1024
        target, args, icon = (ctypes.create_unicode_buffer(n) for _ in range(3))
        idx = ctypes.c_int()
        _call(link, 3, target, n, None, 0x4, argtypes=(ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD))  # GetPath (SLGP_RAWPATH)
        _call(link, 10, args, n, argtypes=(ctypes.c_wchar_p, ctypes.c_int))                     # GetArguments
        _call(link, 16, icon, n, ctypes.byref(idx), argtypes=(ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p))  # GetIconLocation
        store = _qi(link, IID_IPropertyStore)
        key = PROPERTYKEY(GUID(PKEY_AppUserModel_ID[0]), PKEY_AppUserModel_ID[1])
        pv = PROPVARIANT()
        _call(store, 5, ctypes.byref(key), ctypes.byref(pv), argtypes=(ctypes.c_void_p, ctypes.c_void_p))  # GetValue
        app_id = ctypes.wstring_at(pv.p) if pv.vt == VT_LPWSTR and pv.p else None
        ctypes.windll.ole32.PropVariantClear(ctypes.byref(pv))
        return {"app_id": app_id, "icon": icon.value, "icon_index": idx.value, "target": target.value, "args": args.value}
    finally:
        _release(store)
        _release(pf)
        _release(link)


def pythonw(root):
    """The app's own pythonw (full download), else the one running this script."""
    own = os.path.join(root, "Python", "pythonw.exe")
    if os.path.exists(own):
        return own
    exe = sys.executable
    alt = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return alt if os.path.exists(alt) else exe


def launcher_shortcut(lnk, root):
    root = os.path.abspath(root)
    script = os.path.join(root, "Launcher", "ironmon_launcher.pyw")
    icon = os.path.join(root, "Launcher", "assets", "icon.ico")
    return create(lnk, pythonw(root), f'"{script}"', root, icon)


def folders():
    """(Start menu Programs folder, Desktop folder) for this user."""
    out = []
    for csidl in (0x0002, 0x0010):                                          # CSIDL_PROGRAMS, CSIDL_DESKTOPDIRECTORY
        buf = ctypes.create_unicode_buffer(260)
        hr = ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
        if hr != 0 or not os.path.isabs(buf.value):
            raise OSError(f"Windows didn't give a folder for shortcuts ({hr:#x})")
        out.append(buf.value)
    return tuple(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make Ironmon Launcher shortcuts")
    ap.add_argument("--desktop", action="store_true", help="also put one on the desktop")
    ap.add_argument("--no-start-menu", action="store_true")
    ap.add_argument("--root", default=os.path.dirname(HERE))
    a = ap.parse_args(argv)
    programs, desktop = folders()
    made = []
    if not a.no_start_menu:
        made.append(launcher_shortcut(os.path.join(programs, NAME + ".lnk"), a.root))
    if a.desktop:
        made.append(launcher_shortcut(os.path.join(desktop, NAME + ".lnk"), a.root))
    for m in made:
        print(f"Shortcut: {m}")
    import json
    with open(os.path.join(HERE, "shortcuts.json"), "w", encoding="utf-8") as f:   # so first start does this once
        json.dump({"made": made, "app_id": APP_ID}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
