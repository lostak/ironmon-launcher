"""Patch formats and byte-level effects.

IPS and BPS are applied by romtools (its checked implementations). UPS is applied here.
Every patch is turned into its *effect*: the byte ranges it writes and the bytes it puts there,
measured against the clean ROM. Effects let us stack BPS/UPS patches (whose built-in source
checksum only matches the clean ROM) and find patches that write the same bytes.
"""
import struct
import zlib

from ._paths import romtools

PatchError = romtools.PatchError

MAGIC = {b"PATCH": "ips", b"BPS1": "bps", b"UPS1": "ups"}
EXTS = {".ips": "ips", ".bps": "bps", ".ups": "ups"}


def patch_format(data):
    for magic, fmt in MAGIC.items():
        if data.startswith(magic):
            return fmt
    return None


def _vlq(p, i):
    """byuu's variable-length number (BPS and UPS share it)."""
    value, shift = 0, 1
    while True:
        if i >= len(p):
            raise PatchError("The patch ends in the middle of a number (truncated file).")
        x = p[i]
        i += 1
        value += (x & 0x7F) * shift
        if x & 0x80:
            return value, i
        shift <<= 7
        value += shift


def header_info(data):
    """Sizes and checksums a BPS/UPS patch declares (None for IPS)."""
    fmt = patch_format(data)
    if fmt not in ("bps", "ups") or len(data) < 16:
        return None
    src_size, i = _vlq(data, 4)
    tgt_size, i = _vlq(data, i)
    src_crc, tgt_crc, patch_crc = struct.unpack("<III", data[-12:])
    return {"format": fmt, "source_size": src_size, "target_size": tgt_size,
            "source_crc32": f"{src_crc:08x}", "target_crc32": f"{tgt_crc:08x}",
            "patch_crc_ok": (zlib.crc32(data[:-4]) & 0xFFFFFFFF) == patch_crc}


def apply_ups(rom, patch):
    """Apply a UPS patch. Checks the patch, source and target CRC32s."""
    if not patch.startswith(b"UPS1") or len(patch) < 18:
        raise PatchError("Not a UPS patch.")
    src_crc, tgt_crc, patch_crc = struct.unpack("<III", patch[-12:])
    if (zlib.crc32(patch[:-4]) & 0xFFFFFFFF) != patch_crc:
        raise PatchError("The UPS patch file is damaged (its own checksum is wrong).")
    in_size, i = _vlq(patch, 4)
    out_size, i = _vlq(patch, i)
    if len(rom) != in_size or (zlib.crc32(rom) & 0xFFFFFFFF) != src_crc:
        raise PatchError("This UPS patch was made for a different ROM (source checksum doesn't match).")
    out = bytearray(rom[:out_size])
    if out_size > len(out):
        out.extend(b"\x00" * (out_size - len(out)))
    end = len(patch) - 12
    pos = 0
    while i < end:
        skip, i = _vlq(patch, i)
        pos += skip
        while True:
            if i >= end:
                raise PatchError("The UPS patch is truncated.")
            x = patch[i]
            i += 1
            if x == 0:
                break
            if pos < out_size:
                out[pos] ^= x
            pos += 1
        pos += 1
    out = bytes(out)
    if (zlib.crc32(out) & 0xFFFFFFFF) != tgt_crc:
        raise PatchError("The patched ROM failed the UPS target checksum.")
    return out


def apply_any(rom, patch):
    fmt = patch_format(patch)
    if fmt == "ups":
        return apply_ups(rom, patch)
    if fmt in ("ips", "bps"):
        return romtools.apply_patch(rom, patch)
    raise PatchError("Not an IPS, BPS or UPS patch.")


def ips_ranges(patch):
    """[(start, end)] written by an IPS patch, merged, without applying it."""
    recs, _trunc = romtools.patching.parse_ips(patch)
    return merge([(off, off + len(data)) for off, data in recs if data])


def merge(ranges):
    ranges = sorted(r for r in ranges if r[1] > r[0])
    out = []
    for a, b in ranges:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def diff_ranges(a, b, block=4096):
    """Byte ranges where b differs from a (b may be longer: the tail counts as changed)."""
    n = min(len(a), len(b))
    out = []
    mv_a, mv_b = memoryview(a), memoryview(b)
    for start in range(0, n, block):
        end = min(start + block, n)
        if mv_a[start:end] == mv_b[start:end]:
            continue
        i = start
        while i < end:
            if a[i] != b[i]:
                j = i + 1
                while j < end and a[j] != b[j]:
                    j += 1
                out.append((i, j))
                i = j
            else:
                i += 1
    if len(b) > n:
        out.append((n, len(b)))
    return merge(out)


class Effect:
    """What a patch does to the clean ROM: writes [(start, bytes)] and the output size."""

    def __init__(self, ranges, out, size):
        self.ranges = ranges
        self.writes = [(s, bytes(out[s:e])) for s, e in ranges]
        self.size = size

    @property
    def changed_bytes(self):
        return sum(e - s for s, e in self.ranges)

    def apply_to(self, buf):
        if self.size > len(buf):
            buf.extend(b"\xff" * (self.size - len(buf)))
        for s, data in self.writes:
            buf[s:s + len(data)] = data
        return buf


def effect(clean, patch):
    """Apply a patch to the clean ROM and record its effect. Raises PatchError."""
    out = apply_any(clean, patch)
    if patch_format(patch) == "ips":
        ranges = merge(ips_ranges(patch) + ([(len(clean), len(out))] if len(out) > len(clean) else []))
    else:
        ranges = diff_ranges(clean, out)
    return Effect(ranges, out, len(out))


def overlaps(e1, e2):
    """[(start, end, same_bytes)] where two effects write the same addresses."""
    out = []
    i = j = 0
    r1, r2 = e1.ranges, e2.ranges
    w1 = dict(e1.writes)
    w2 = dict(e2.writes)
    while i < len(r1) and j < len(r2):
        a1, b1 = r1[i]
        a2, b2 = r2[j]
        lo, hi = max(a1, a2), min(b1, b2)
        if lo < hi:
            d1 = w1[a1][lo - a1:hi - a1]
            d2 = w2[a2][lo - a2:hi - a2]
            out.append((lo, hi, d1 == d2))
        if b1 < b2:
            i += 1
        else:
            j += 1
    return out
