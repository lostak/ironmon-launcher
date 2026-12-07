"""Ports of published ROM patches to a sibling game, made on the user's own computer from their own files.

  faster_ruby_port      DrMaple's Faster Sapphire 1.0  -> Pokemon Ruby v1.1
  faster_leafgreen_port DrMaple's Faster FireRed 1.3.2 -> Pokemon LeafGreen v1.1

Sibling games (Ruby/Sapphire, FireRed/LeafGreen) are built from one source, so nearly every byte a
patch touches sits in the other game a fixed distance away. Each port's map in data/ports/ lists,
for every stretch the patch writes: where it is in each game, which pointers (and Thumb BL calls)
around it have to be turned back into the patch's game first, and which ones in the patched result
move forward into the target game. Inputs and the result are pinned by SHA-1, so the port either
reproduces exactly the ROM that was checked, or refuses. See docs/GAME_PARITY.md.
"""
import hashlib
import json
import os

MODULE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTS_DIR = os.path.join(MODULE, "data", "ports")

PORTS = {
    "faster_ruby_port": {
        "map": "faster_sapphire_to_ruby.json",
        "out_name": "Faster Ruby (port of Faster Sapphire 1.0).ips",
        "source_mod": "faster_sapphire", "source_name": "Faster Sapphire 1.0 (Faster.Sapphire.V1.0.ips)",
        "rom_name": "Pokemon Ruby v1.1 (rev 1)",
    },
    "faster_leafgreen_port": {
        "map": "faster_firered_to_leafgreen.json",
        "out_name": "Faster LeafGreen (port of Faster FireRed 1.3.2).ips",
        "source_mod": "faster_firered", "source_name": "Faster FireRed 1.3.2 (Faster.FireRed.1.3.2.ips)",
        "rom_name": "Pokemon LeafGreen v1.1 (rev 1)",
    },
}
# kept for callers of the first version
RECIPE = os.path.join(PORTS_DIR, PORTS["faster_ruby_port"]["map"])
OUT_NAME = PORTS["faster_ruby_port"]["out_name"]


class PortError(Exception):
    pass


def read_ips(data):
    if data[:5] != b"PATCH":
        raise PortError("Not an IPS patch.")
    i, recs = 5, []
    while data[i:i + 3] != b"EOF":
        if i + 5 > len(data):
            raise PortError("The IPS patch is cut short.")
        off = int.from_bytes(data[i:i + 3], "big")
        size = int.from_bytes(data[i + 3:i + 5], "big")
        i += 5
        if size == 0:
            run = int.from_bytes(data[i:i + 2], "big")
            recs.append((off, bytes([data[i + 2]]) * run))
            i += 3
        else:
            recs.append((off, data[i:i + size]))
            i += size
    return recs


def write_ips(old, new):
    """An IPS turning old into new (same size). Records never start at 0x454F46 ("EOF")."""
    out = bytearray(b"PATCH")
    i, n = 0, len(old)
    while i < n:
        if old[i] == new[i]:
            i += 1
            continue
        j = i
        while j < n and j - i < 0xFFFF:
            if old[j] != new[j]:
                j += 1
                continue
            k = j
            while k < n and k - j < 6 and old[k] == new[k]:
                k += 1
            if k < n and k - j < 6 and old[k] != new[k] and k - i < 0xFFFF:
                j = k  # a short equal gap inside a run: keep it in this record
                continue
            break
        start = i
        if start == 0x454F46:
            start -= 1
        out += start.to_bytes(3, "big") + (j - start).to_bytes(2, "big") + new[start:j]
        i = j
    return bytes(out + b"EOF")


def _move_pointer(win, k, d):
    v = int.from_bytes(win[k:k + 4], "little")
    win[k:k + 4] = ((v + d) & 0xFFFFFFFF).to_bytes(4, "little")


def _move_bl(win, k, d):
    """Change a Thumb BL pair's branch offset by d bytes."""
    h1 = int.from_bytes(win[k:k + 2], "little")
    h2 = int.from_bytes(win[k + 2:k + 4], "little")
    if (h1 >> 11) != 0b11110 or (h2 >> 11) != 0b11111:
        raise PortError("The map expects a call instruction where there isn't one. Nothing was written.")
    off = ((h1 & 0x7FF) << 12) | ((h2 & 0x7FF) << 1)
    if off & (1 << 22):
        off -= 1 << 23
    off = (off + d) & ((1 << 23) - 1)
    win[k:k + 2] = (0xF000 | (off >> 12)).to_bytes(2, "little")
    win[k + 2:k + 4] = (0xF800 | ((off >> 1) & 0x7FF)).to_bytes(2, "little")


def load_map(port_id):
    with open(os.path.join(PORTS_DIR, PORTS[port_id]["map"]), encoding="utf-8") as fh:
        return json.load(fh)


def port(ips_bytes, rom_bytes, recipe=None, port_id="faster_ruby_port"):
    """(ips for the target game, patched rom bytes). Raises PortError if an input isn't the expected file."""
    info = PORTS[port_id]
    if recipe is None:
        recipe = load_map(port_id)
    if hashlib.sha1(ips_bytes).hexdigest() != recipe["input_ips_sha1"]:
        raise PortError(f"That isn't {info['source_name']} from DrMaple's release.")
    if hashlib.sha1(rom_bytes).hexdigest() != recipe["rom_sha1"]:
        raise PortError(f"That ROM isn't a clean English {info['rom_name']}. The port only works on that one.")
    writes = {}
    for off, data in read_ips(ips_bytes):
        for i, b in enumerate(data):
            writes[off + i] = b
    out = bytearray(rom_bytes)
    for c in recipe["clusters"]:
        s, r, n = c["src"], c["dst"], c["length"]
        win = bytearray(rom_bytes[r:r + n])
        for k, d in c.get("unrelocate", []):  # target-game pointers -> the values the patch was made against
            _move_pointer(win, k, d)
        for k, d in c.get("unbl", []):
            _move_bl(win, k, d)
        for i in range(n):
            if s + i in writes:
                win[i] = writes[s + i]
        for k, d in c.get("relocate", []):  # pointers in the patched result -> the target game
            _move_pointer(win, k, d)
        for k, d in c.get("bl", []):
            _move_bl(win, k, d)
        out[r:r + n] = win
    if hashlib.sha1(out).hexdigest() != recipe["result_rom_sha1"]:
        raise PortError("The ported ROM doesn't match the checked result. Nothing was written.")
    return write_ips(rom_bytes, bytes(out)), bytes(out)
