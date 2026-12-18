"""Live check of the Tracker Plus extensions in BizHawk, without touching the real install.

    python tools/live_check.py --rom <rom.gba> --save <file.SaveRAM> [--seconds 90] [--copy C:\\Users\\<you>\\IronmonLiveCheck]

What it does:
  1. Makes (or refreshes) a private copy of BizHawk and the Ironmon Tracker (no ROMs, logs or saves are copied),
     and points the copy at itself: ironmon_tracker\\knownworkingdir.txt, the paths in NewRunProfiles.json, and
     Settings.ini (no ROM rolling, no active profile, no network, LauncherBridge off, the Tracker Plus extensions on).
     Without these the copied Tracker follows its known folder back to the real install and saves there.
  2. Puts this module's extensions into the copy and the ROM + save next to it.
  3. Starts BizHawk with a small driver script that gets past the title screen into the save, and grabs the BizHawk
     window (PrintWindow, so other windows on top don't matter) every 2 seconds.
  4. Checks that nothing in the real Ironmon-Tracker, Launcher\\data or BizHawk folders changed, and writes
     <copy>\\shots\\infobox.png: every different state of the tracker's info box, one under another.

It won't start while any other BizHawk is running: the launcher watches for BizHawk windows and can take a new one
over as the game. Run it only while the launcher and BizHawk are closed.

Exit code 0 when the run finished and the real install is untouched, 1 when the real install changed, 2 when it
didn't start. Needs Pillow for the contact sheet (optional).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(HERE)
IRONMON = os.path.dirname(os.path.dirname(MODULE))
EXTENSIONS = ["TPBossCheck", "TPLevelPlanner", "TPTimeline", "TPCoverage", "TPLeadDetails"]
WATCH = [os.path.join(IRONMON, "Ironmon-Tracker"), os.path.join(IRONMON, "Launcher", "data"), os.path.join(IRONMON, "BizHawk")]

DRIVER = r'''-- Live-check driver (tools/live_check.py): load the save, run for a while, exit. Runs in the private copy only.
local f, T0 = 0, nil
event.onframestart(function()
  f = f + 1
  if f < 1400 then
    local k = (f % 60 < 5) and ((f // 60) % 2 == 0 and "Start" or "A") or nil
    if k then joypad.set({ [k] = true }) end
  end
end)
event.onframeend(function()
  if f == 1700 then client.speedmode(100) end
  if f == 1800 then T0 = os.time() end
  if T0 and os.time() - T0 > SECONDS then client.exit() end
end)
client.speedmode(400)
dofile(TRACKER)
'''

GRAB = r'''param([int]$procId, [string]$out, [int]$count, [int]$every)
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Text; using System.Runtime.InteropServices;
public class LiveGrab {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  public struct RECT { public int L, T, R, B; }
  public static IntPtr FindMain(uint pid) {
    IntPtr best = IntPtr.Zero; int area = 0;
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p);
      if (p == pid && IsWindowVisible(h)) { var sb = new StringBuilder(256); GetWindowText(h, sb, 256);
        RECT r; GetWindowRect(h, out r); int a = (r.R - r.L) * (r.B - r.T);
        if (sb.Length > 0 && !sb.ToString().StartsWith("Lua Console") && a > area) { area = a; best = h; } }
      return true; }, IntPtr.Zero);
    return best; } }
"@
[LiveGrab]::SetProcessDPIAware() | Out-Null
for ($i = 0; $i -lt $count; $i++) {
  Start-Sleep $every
  if (-not (Get-Process -Id $procId -ErrorAction SilentlyContinue)) { break }
  $h = [LiveGrab]::FindMain([uint32]$procId); if ($h -eq [IntPtr]::Zero) { continue }
  $r = New-Object LiveGrab+RECT; [LiveGrab]::GetWindowRect($h, [ref]$r) | Out-Null
  $bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
  $g = [System.Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
  [LiveGrab]::PrintWindow($h, $hdc, 2) | Out-Null; $g.ReleaseHdc($hdc)
  $bmp.Save(("{0}\w{1:D3}.png" -f $out, $i)); $g.Dispose(); $bmp.Dispose()
}
'''


def snapshot(folders):
    """{path: (mtime_ns, size)} for every file under the folders."""
    out = {}
    for top in folders:
        for root, _, files in os.walk(top):
            for name in files:
                p = os.path.join(root, name)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out[p] = (st.st_mtime_ns, st.st_size)
    return out


# The launcher's embedded browser profile changes on its own whenever the launcher is open
IGNORE = (os.path.join(IRONMON, "Launcher", "data", "window") + os.sep,)


def changed(before, after):
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p) and not p.startswith(IGNORE))


def busy():
    """Why not to start a check now (another BizHawk is running: the launcher may adopt ours as the game), or None."""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EmuHawk.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace").stdout
    except (OSError, subprocess.SubprocessError):
        return None
    if "EmuHawk.exe" in out:
        return "another BizHawk is running; close it first (the launcher can take over a new BizHawk window as the game)"
    return None


def isolate_settings(s):
    """Settings.ini text for the private copy: no ROM rolling, no active profile, no network, LauncherBridge off and
    its paths gone, the Tracker Plus extensions on."""
    for key, value in (("Generate_ROM_each_time", "false"), ("Use_premade_ROMs", "false"), ("Randomizer_JAR", ""),
                       ("Source_ROM", ""), ("Settings_File", ""), ("Active_Profile", ""), ("AutoConnectStartup", "false")):
        s = re.sub(rf"(?m)^{key}=.*$", f"{key}={value}", s)
    s = re.sub(r"(?m)^LauncherBridge_\w+=.*\n", "", s)
    head, sep, rest = s.partition("[extensions]\n")
    if sep:
        body, nxt, tail = rest.partition("\n[")
        keep = [ln for ln in body.splitlines() if ln and ln.split("=")[0] not in EXTENSIONS + ["LauncherBridge"]]
        body = "\n".join(keep + ["LauncherBridge=false"] + [f"{e}=true" for e in EXTENSIONS]) + "\n"
        s = head + sep + body + nxt + tail
    else:
        s = s.rstrip("\n") + "\n\n[extensions]\nLauncherBridge=false\n" + "".join(f"{e}=true\n" for e in EXTENSIONS)
    return s


def make_copy(copy):
    """Copy BizHawk and the Tracker (no ROMs, logs, saves or screenshots), then point the copy at itself."""
    for name, skip_dirs, skip_files in (("BizHawk", ["SaveRAM", "State", "Screenshots"], []),
                                        ("Ironmon-Tracker", [], ["*.gba", "*.log", "*.zip"])):
        cmd = ["robocopy", os.path.join(IRONMON, name), os.path.join(copy, name), "/E", "/NFL", "/NDL", "/NJH", "/NJS"]
        if skip_dirs:
            cmd += ["/XD"] + skip_dirs
        if skip_files:
            cmd += ["/XF"] + skip_files
        if subprocess.run(cmd, capture_output=True).returncode >= 8:
            raise SystemExit(f"robocopy failed for {name}")
    tracker = os.path.join(copy, "Ironmon-Tracker")
    with open(os.path.join(tracker, "ironmon_tracker", "knownworkingdir.txt"), "w", encoding="utf-8") as f:
        f.write(tracker + os.sep)
    profiles = os.path.join(tracker, "ironmon_tracker", "NewRunProfiles.json")
    if os.path.exists(profiles):
        with open(profiles, encoding="utf-8") as f:
            text = f.read()
        real = json.dumps(IRONMON + os.sep)[1:-1]
        mine = json.dumps(copy + os.sep)[1:-1]
        with open(profiles, "w", encoding="utf-8") as f:
            f.write(text.replace(real, mine))
    settings = os.path.join(tracker, "Settings.ini")
    with open(settings, encoding="utf-8-sig") as f:
        s = f.read()
    s = isolate_settings(s)
    with open(settings, "w", encoding="utf-8") as f:
        f.write(s)
    config = os.path.join(copy, "BizHawk", "config.ini")
    if os.path.exists(config):
        with open(config, encoding="utf-8-sig") as f:
            c = f.read()
        with open(config, "w", encoding="utf-8") as f:
            f.write(c.replace('"SoundEnabled": true', '"SoundEnabled": false'))


def contact_sheet(shots, out):
    try:
        from PIL import Image
    except ImportError:
        return 0
    crops, seen = [], set()
    for name in sorted(os.listdir(shots)):
        if not name.startswith("w") or not name.endswith(".png"):
            continue
        with Image.open(os.path.join(shots, name)) as im:
            im = im.convert("RGB")
            w, h = im.size
            crop = im.crop((w - 300, h - 52, w - 10, h - 8))
        key = hashlib.md5(crop.tobytes()).hexdigest()
        if key not in seen:
            seen.add(key)
            crops.append(crop)
    if not crops:
        return 0
    cw, ch = crops[0].size
    sheet = Image.new("RGB", (cw, ch * len(crops)), "white")
    for i, c in enumerate(crops):
        sheet.paste(c, (0, i * ch))
    sheet.save(out)
    return len(crops)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rom", required=True)
    ap.add_argument("--save", required=True, help="a BizHawk .SaveRAM for that ROM with an in-game save")
    ap.add_argument("--copy", default=os.path.join(os.path.dirname(IRONMON), "IronmonLiveCheck"))
    ap.add_argument("--seconds", type=int, default=90)
    ap.add_argument("--refresh", action="store_true", help="copy BizHawk and the Tracker again")
    a = ap.parse_args(argv)
    copy = os.path.abspath(a.copy)
    reason = busy()
    if reason:
        print("not started: " + reason)
        return 2
    if os.path.commonpath([copy, IRONMON]) == IRONMON:
        raise SystemExit("the copy must be outside the real install")
    if a.refresh or not os.path.isdir(os.path.join(copy, "BizHawk")):
        os.makedirs(copy, exist_ok=True)
        make_copy(copy)
    tracker = os.path.join(copy, "Ironmon-Tracker")
    for e in EXTENSIONS:
        shutil.copy2(os.path.join(MODULE, "extensions", e + ".lua"), os.path.join(tracker, "extensions"))
    stem = "LiveCheck"
    shutil.copy2(a.rom, os.path.join(copy, stem + ".gba"))
    os.makedirs(os.path.join(copy, "BizHawk", "GBA", "SaveRAM"), exist_ok=True)
    shutil.copy2(a.save, os.path.join(copy, "BizHawk", "GBA", "SaveRAM", stem + ".SaveRAM"))
    shots = os.path.join(copy, "shots", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(shots)
    driver = os.path.join(copy, "driver.lua")
    with open(driver, "w", encoding="utf-8") as f:
        f.write(f"SECONDS = {a.seconds}\nTRACKER = {json.dumps(os.path.join(tracker, 'Ironmon-Tracker.lua'))}\n" + DRIVER)
    grab = os.path.join(copy, "grab.ps1")
    with open(grab, "w", encoding="utf-8") as f:
        f.write(GRAB)

    before = snapshot(WATCH)
    proc = subprocess.Popen([os.path.join(copy, "BizHawk", "EmuHawk.exe"), f"--lua={driver}", os.path.join(copy, stem + ".gba")],
                            cwd=os.path.join(copy, "BizHawk"))
    count = (a.seconds + 40) // 2
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", grab, "-procId", str(proc.pid),
                    "-out", shots, "-count", str(count), "-every", "2"], capture_output=True)
    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()
    touched = changed(before, snapshot(WATCH))
    states = contact_sheet(shots, os.path.join(shots, "infobox.png"))
    print(f"screenshots: {shots} ({states} info box states in infobox.png)")
    if touched:
        print("REAL INSTALL CHANGED:\n  " + "\n  ".join(touched))
        return 1
    print("real install untouched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
