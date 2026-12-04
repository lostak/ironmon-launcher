"""python qa\\listpid.py <exe name or pid> : every top-level window of that process (debug helper)."""
import sys
import probe

want = sys.argv[1].lower()
z = probe.z_order()
for h in probe.all_top():
    pid, exe = probe.exe_of(h)
    if want in (exe.lower(), str(pid)):
        i = probe.info(h, z)
        print(h, i["z"], repr(i["title"][:50]), i["class"][:40], "vis", i["visible"], "icon", i["iconic"], "top", i["topmost"],
              "cloak", i["cloaked"], i["rect"], "owner", i["owner"])
