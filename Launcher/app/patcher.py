"""Minimal IPS and BPS patch appliers (enough for the Smart AI and pseudo-fluctuating patches)."""
import zlib


class PatchError(Exception):
    pass


def apply_ips(rom: bytes, patch: bytes) -> bytes:
    if not patch.startswith(b"PATCH"):
        raise PatchError("Not an IPS patch")
    out = bytearray(rom)
    i = 5
    while i < len(patch):
        if patch[i:i + 3] == b"EOF":
            i += 3
            if len(patch) - i == 3:  # optional truncate extension
                out = out[:int.from_bytes(patch[i:i + 3], "big")]
            break
        off = int.from_bytes(patch[i:i + 3], "big")
        size = int.from_bytes(patch[i + 3:i + 5], "big")
        i += 5
        if size == 0:  # RLE record
            run = int.from_bytes(patch[i:i + 2], "big")
            data = patch[i + 2:i + 3] * run
            i += 3
        else:
            data = patch[i:i + size]
            i += size
        end = off + len(data)
        if end > len(out):
            out.extend(b"\0" * (end - len(out)))
        out[off:end] = data
    return bytes(out)


def _bps_num(p, i):
    data, shift = 0, 1
    while True:
        x = p[i]
        i += 1
        data += (x & 0x7F) * shift
        if x & 0x80:
            return data, i
        shift <<= 7
        data += shift


def bps_source_crc(patch: bytes) -> int:
    return int.from_bytes(patch[-12:-8], "little")


def apply_bps(rom: bytes, patch: bytes) -> bytes:
    if not patch.startswith(b"BPS1"):
        raise PatchError("Not a BPS patch")
    if zlib.crc32(patch[:-4]) != int.from_bytes(patch[-4:], "little"):
        raise PatchError("The BPS patch file is damaged")
    if zlib.crc32(rom) != bps_source_crc(patch):
        raise PatchError("This patch is for a different version of the ROM")
    i = 4
    src_size, i = _bps_num(patch, i)
    tgt_size, i = _bps_num(patch, i)
    meta_size, i = _bps_num(patch, i)
    i += meta_size
    out = bytearray()
    src_rel = tgt_rel = 0
    end = len(patch) - 12
    while i < end:
        data, i = _bps_num(patch, i)
        cmd, length = data & 3, (data >> 2) + 1
        if cmd == 0:  # SourceRead
            out += rom[len(out):len(out) + length]
        elif cmd == 1:  # TargetRead
            out += patch[i:i + length]
            i += length
        else:
            d, i = _bps_num(patch, i)
            delta = -(d >> 1) if d & 1 else d >> 1
            if cmd == 2:  # SourceCopy
                src_rel += delta
                out += rom[src_rel:src_rel + length]
                src_rel += length
            else:  # TargetCopy (may overlap, copy byte by byte)
                tgt_rel += delta
                for _ in range(length):
                    out.append(out[tgt_rel])
                    tgt_rel += 1
    if len(out) != tgt_size:
        raise PatchError("BPS patch produced the wrong size")
    if zlib.crc32(out) != int.from_bytes(patch[-8:-4], "little"):
        raise PatchError("BPS patch result failed its checksum")
    return bytes(out)


def apply_patch(rom: bytes, patch: bytes) -> bytes:
    if patch.startswith(b"PATCH"):
        return apply_ips(rom, patch)
    if patch.startswith(b"BPS1"):
        return apply_bps(rom, patch)
    raise PatchError("Unsupported patch format (use .ips or .bps)")
