r"""Make a ported speed-up patch on your own computer (experimental).

  python tools\make_port.py faster_ruby_port      <Faster.Sapphire.V1.0.ips>  <Ruby v1.1 ROM>     [output folder]
  python tools\make_port.py faster_leafgreen_port <Faster.FireRed.1.3.2.ips>  <LeafGreen v1.1 ROM> [output folder]

Nobody has published a Faster Ruby or a Faster LeafGreen. Ruby/Sapphire and FireRed/LeafGreen are
pairs of games built from one source, so nearly everything DrMaple's Sapphire and FireRed patches
change exists in the sibling game a fixed distance away. This tool replays the patch at those spots
and moves the pointers (and calls) it writes by the same amounts. The maps are in data\ports\. They
were worked out from pret's symbol files and checked byte by byte against clean ROMs.

The output is an IPS for the target game. Drop it in the Mods folder and the Mods tab recognises
it. Nothing is downloaded: only your two files are read, and both must be the exact versions the
map was made from (checked by SHA-1), or the tool stops. Only the small patch is saved.

The original patches are DrMaple's work (github.com/DrMaple). The ports are for your own use:
don't share the output, since the originals have no license that allows it.
"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from ironmods.ports import PORTS, PortError, port  # noqa: E402


def main(argv):
    if len(argv) < 3 or argv[0] not in PORTS:
        print(__doc__)
        return 2
    port_id, folder = argv[0], (argv[3] if len(argv) > 3 else os.getcwd())
    try:
        with open(argv[1], "rb") as fh:
            ips_bytes = fh.read()
        with open(argv[2], "rb") as fh:
            rom_bytes = fh.read()
        ips, _rom = port(ips_bytes, rom_bytes, port_id=port_id)
    except (OSError, PortError) as e:
        print("error:", e)
        return 1
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, PORTS[port_id]["out_name"])
    with open(path, "wb") as fh:
        fh.write(ips)
    print(f"Wrote {path} ({len(ips)} bytes, sha1 {hashlib.sha1(ips).hexdigest()}).")
    print("Experimental: play the opening (intro, first town, first PokeCenter) before a counted attempt.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
