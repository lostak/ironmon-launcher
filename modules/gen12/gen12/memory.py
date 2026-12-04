"""Ways to give the tracker game memory.

The tracker only reads Game Boy work RAM, C000-DFFF. On the Game Boy Color, D000-DFFF is banked; every
address the tracker uses is in bank 1, which is the bank games leave mapped and the one at offset 0x1000
of an emulator's WRAM domain. So offset = address - 0xC000 works for DMG (8 KB WRAM) and GBC (32 KB WRAM).

Any object with  read(addr, length) -> bytes  works as memory. Three are provided:
  WramImage(data)          raw WRAM bytes (8 KB or a full 32 KB GBC WRAM dump)
  DumpFile(path)           the snapshot file the BizHawk bridge script writes (lua/gen12_bridge.lua)
  CallableMemory(fn)       wraps fn(addr, length) -> bytes, e.g. an embedded emulator's memory API
"""
import os, struct

MAGIC = b"G12W"
HEADER = struct.Struct("<4sBI16s")  # magic, format version, frame counter, ROM header title (0x134..0x143)
WRAM_SIZE = 0x2000


class MemoryError_(Exception):
    pass


class WramImage:
    def __init__(self, data):
        if len(data) < WRAM_SIZE:
            raise MemoryError_(f"WRAM image is {len(data)} bytes, need at least {WRAM_SIZE}")
        self.data = bytes(data)

    def read(self, addr, length):
        off = addr - 0xC000
        if off < 0 or off + length > WRAM_SIZE:
            raise MemoryError_(f"address {addr:#06x}+{length} is outside C000-DFFF")
        return self.data[off:off + length]


class CallableMemory:
    def __init__(self, fn):
        self.fn = fn

    def read(self, addr, length):
        return bytes(self.fn(addr, length))


def parse_dump(raw):
    """(frame, rom_title, WramImage) from the bytes of a bridge dump file."""
    if len(raw) < HEADER.size + WRAM_SIZE:
        raise MemoryError_("dump file is truncated")
    magic, version, frame, title = HEADER.unpack_from(raw)
    if magic != MAGIC or version != 1:
        raise MemoryError_("not a gen12 WRAM dump")
    title = title.split(b"\x00")[0].decode("ascii", "replace")
    return frame, title, WramImage(raw[HEADER.size:HEADER.size + WRAM_SIZE])


def build_dump(frame, title, wram):
    """The inverse of parse_dump (used by tests and by emulators that want to feed the file interface)."""
    t = title.encode("ascii")[:16].ljust(16, b"\x00")
    return HEADER.pack(MAGIC, 1, frame & 0xFFFFFFFF, t) + bytes(wram[:WRAM_SIZE])


class DumpFile:
    """Reads the bridge's snapshot file. refresh() returns True when a new frame was loaded."""

    def __init__(self, path):
        self.path = path
        self.frame = None
        self.title = None
        self.image = None
        self.mtime = None

    def refresh(self):
        try:
            st = os.stat(self.path)
        except OSError:
            return False
        if self.mtime == st.st_mtime_ns and self.image is not None:
            return False
        try:
            with open(self.path, "rb") as f:
                raw = f.read()
            frame, title, image = parse_dump(raw)
        except (OSError, MemoryError_):
            return False  # caught mid-write; try again next poll
        self.mtime = st.st_mtime_ns
        changed = frame != self.frame
        self.frame, self.title, self.image = frame, title, image
        return changed

    def read(self, addr, length):
        if self.image is None:
            raise MemoryError_("no dump loaded yet")
        return self.image.read(addr, length)
