r"""Make a Ruby version of DrMaple's Faster Sapphire on your own computer (experimental).

  python tools\port_faster_sapphire.py <Faster.Sapphire.V1.0.ips> <Ruby v1.1 ROM> [output folder]

Nobody has published a Faster Ruby. Ruby and Sapphire are the same program with a few
version-specific bits, so in most places Ruby holds the same bytes as Sapphire, a fixed number
of bytes further on. This tool replays Faster Sapphire's changes on Ruby at those spots, and moves
the script pointers the patch writes by the same amounts. The map (which spots, how far, and which
bytes are pointers) is in data\ports\faster_sapphire_to_ruby.json. It was worked out from pret's
pokeruby / pokesapphire symbol files and checked byte by byte against a clean Ruby v1.1.

What you get is an IPS for Ruby v1.1 (rev 1): "Faster Ruby (port of Faster Sapphire 1.0).ips".
Drop it in the Mods folder and the Mods tab recognises it. Nothing is downloaded. Only your two
files are read, and both must match the exact versions the map was made from (checked by SHA-1),
or the tool stops. The patched ROM is never saved, only the small patch.

Faster Sapphire is DrMaple's work (github.com/DrMaple/ironmon-patches). The port is for your own
use: don't share the output, since the original has no license that allows it.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def main(argv):
    """Same as: python tools\\make_port.py faster_ruby_port <ips> <rom> [folder]."""
    sys.path.insert(0, HERE)
    import make_port
    return make_port.main(["faster_ruby_port"] + list(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
