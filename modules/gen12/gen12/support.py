"""Which Game Boy ROMs the gen12 tracker can read, checked before a game starts (no popups, no guessing at runtime).

The tracker's RAM addresses come from pret's English builds (data/symbols.json). Those builds are byte-identical to
the cartridges below, so a ROM with one of these SHA-1s is verified. Crystal 1.0, 1.1 and the Australian release
share one RAM layout in pret, so all three are verified. A Japanese cartridge (header destination code 0) has a
different RAM layout and is not supported. Any other ROM of a known title (a European language, a patched or already
randomized file) is "unverified": the tracker will try it, but its readings may be wrong.
"""
import hashlib

from . import games

# pret roms.sha1 (pokered, pokeyellow, pokegold, pokecrystal), 2026-12
VERIFIED = {
    "ea9bcae617fdf159b045185467ae58b2e4a48b9a": ("red", "Red (English)"),
    "d7037c83e1ae5b39bde3c30787637ba1d4c48ce2": ("blue", "Blue (English)"),
    "cc7d03262ebfaf2f06772c1a480c7d9d5f4a38e1": ("yellow", "Yellow (English)"),
    "d8b8a3600a465308c9953dfa04f0081c05bdcb94": ("gold", "Gold (English)"),
    "49b163f7e57702bc939d642a18f591de55d92dae": ("silver", "Silver (English)"),
    "f4cd194bdee0d04ca4eac29e09b8e4e9d818c133": ("crystal", "Crystal 1.0 (English)"),
    "f2f52230b536214ef7c9924f483392993e226cfb": ("crystal", "Crystal 1.1 (English)"),
    "a0fc810f1d4e124434f7be2c989ab5b5892ddf36": ("crystal", "Crystal (Australia)"),
}


def check(data):
    """data: the whole ROM. -> {game, supported (True/False), verified, version, reason}."""
    data = bytes(data)
    game = games.detect(data[:0x150]) if len(data) >= 0x150 else None
    if not game:
        return {"game": None, "supported": False, "verified": False, "version": None,
                "reason": "Not a Pokemon Red, Blue, Yellow, Gold, Silver or Crystal ROM"}
    sha1 = hashlib.sha1(data).hexdigest()
    if sha1 in VERIFIED:
        return {"game": game, "supported": True, "verified": True, "version": VERIFIED[sha1][1], "reason": None}
    if data[0x14A] == 0:
        return {"game": game, "supported": False, "verified": False, "version": "Japanese",
                "reason": "Japanese cartridges keep their data at other addresses; use an English ROM"}
    return {"game": game, "supported": True, "verified": False, "version": None,
            "reason": "Not a known English cartridge (another language, or already patched): tracking may be wrong"}
