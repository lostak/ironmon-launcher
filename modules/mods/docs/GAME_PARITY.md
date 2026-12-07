# Game parity: what each Gen 3 game gets

Goal: Ruby, Sapphire and LeafGreen get everything Emerald and FireRed get, wherever a real
equivalent exists. This file lists each mod that is limited to some Gen 3 games, why, and what
would fill the gap. `tests/test_mods.py` (`test_game_parity_doc`) checks that every such mod
is listed here.

Last checked: 2026-12-07 (GitHub search, the Tracker wiki, DrMaple's and FDMajora's releases).

## Works on every Gen 3 game

- **All our own Tracker add-ons:** Lead Details, Coverage, Encounter Odds, Boss Check, Level
  Planner and Run Timeline.
- **Lead Follower 1.3:** Ruby and Sapphire were added in 1.3. It covers every English revision
  (v1.0, v1.1 and v1.2), using addresses from pret's pokeruby `.sym` files. Ruby and Sapphire
  have no start menu window id, so the follower finds the start menu by its task instead. Lua
  tests cover all four builds. It still needs a live check in BizHawk on Ruby.
- **Every community Tracker extension listed with no game limit.** These include Calc Atk, HP
  Ruler, Encounter Details, Death Quotes and the streaming add-ons.

## Gaps

| Mod | Games | Why not Ruby / Sapphire / LeafGreen | What would fill it |
|---|---|---|---|
| `faster_emerald`, `faster_emerald_121`, `faster_emerald_121_6pct` | Emerald | DrMaple wrote these for Emerald only. Sapphire has its own smaller `faster_sapphire`. There is no Faster Ruby or Faster LeafGreen anywhere (DrMaple's repos, GitHub search, the Tracker wiki). | **Ruby: done, experimental.** `faster_ruby_port` is Faster Sapphire 1.0 ported to Ruby v1.1, made on your computer (see below). |
| `faster_firered`, `faster_firered_super_kaizo`, `firered_intro_skip` | FireRed | Written for FireRed v1.1 only. LeafGreen has different offsets and no published version. | **LeafGreen: done, experimental.** `faster_leafgreen_port` is Faster FireRed 1.3.2 ported to LeafGreen v1.1, made on your computer (see below). The Super Kaizo variant and the intro skip aren't ported. |
| `majora_emerald_qol`, `majora_firered_qol`, `majora_firered_qol_norun`, `majora_firered_no_surge_puzzle` | Emerald, FireRed | FDMajora's releases (up to 1.0.4) are Emerald and FireRed only. | Nothing published. |
| `kaizo_for_busy_people`, `factory_kaizo` | FireRed | Ruleset patches built for FireRed. | Nothing published (they're separate challenges anyway). |
| `natdex` | Emerald, FireRed | The NatDex ROM hack exists only for FireRed and Emerald. | Can't be filled: there is no Ruby or Sapphire NatDex hack. |
| `emerald_archipelago` | Emerald | Archipelago only generates Emerald ROMs. | Can't be filled. |
| `gunks_emerald`, `emerald_legacy_enhanced`, `emerald_nb` | Emerald | Whole ROM hacks built on Emerald. They're different games, not features. | Not applicable. |
| `roguemon`, `soullink_tracker`, `auto_pedometer`, `crozwords_tourney`, `sprite_is_me`, `safari_info`, `overworld_items` | FireRed, LeafGreen | Their authors support only FRLG. | Nothing to fill from here: they're other people's extensions. |

## Faster Ruby (port of Faster Sapphire)

`faster_ruby_port` fills the Ruby gap. It isn't a download. `Library.make_faster_ruby(rom)`, or
`python tools\port_faster_sapphire.py <Faster.Sapphire.V1.0.ips> <Ruby.gba> <folder>`, builds it
from the user's own Faster Sapphire 1.0 and a clean English Ruby v1.1 (rev 1).

How it works: Ruby and Sapphire are built from the same source (pret pokeruby). Almost every byte
that Faster Sapphire touches exists in Ruby a fixed distance away: +0 in code, +108 or +112 in the
event scripts and map data, and -92 or -96 near the end. There are 403 such stretches in all, taken
from the two games' symbol files. The patch also rewrites script pointers, sometimes only their low
byte. So the port turns the nearby Ruby pointers back into Sapphire values, applies the patch, then
moves every pointer forward to Ruby.

`data/ports/faster_sapphire_to_ruby.json` records which bytes are pointers and how far each moves.
It also holds the SHA-1 of the two input files and of the finished ROM. The tool refuses any other
input and checks the result before writing anything.

Checks made while building the map:
- Every byte the patch doesn't change comes back exactly as clean Ruby has it.
- Every moved pointer lands on a Ruby symbol, inside the patch's own new scripts, or in free space.
- Ruby has 0xFF (free) where the patch adds its new scripts (0x6B0DC0 and 0xFFB890).
- The ROM that romtools makes from the output IPS matches the checked result.

One block of the patch at 0xFFB890 is left over from Faster Emerald and holds Emerald addresses.
Nothing jumps to it, in Sapphire or in Ruby, so it is copied as is.

It is still experimental until someone plays it. Before a counted attempt, play the intro,
Littleroot (Mom and the running shoes), Route 101 and 103, Birch's lab, and one PokeCenter.

## Faster LeafGreen (port of Faster FireRed)

`faster_leafgreen_port` fills the LeafGreen gap the same way. It isn't a download either.
`Library.make_port("faster_leafgreen_port", rom)`, or
`python tools\make_port.py faster_leafgreen_port <Faster.FireRed.1.3.2.ips> <LeafGreen.gba> <folder>`,
builds it from the user's own Faster FireRed 1.3.2 and a clean English LeafGreen v1.1 (rev 1).

FireRed and LeafGreen are both built from pret pokefirered. Faster FireRed is much bigger than
Faster Sapphire (3398 records), but every one of the 239 FireRed symbols it touches exists in
LeafGreen with the same size, and none of its text is version-specific. The map
(`data/ports/faster_firered_to_leafgreen.json`) has 394 stretches. 95 of them are new code in
free space, which is free in LeafGreen at the same address. It also moves Thumb calls (BL) whose
target shifts between the games, not just pointers.

The same checks were made: unchanged bytes come back as clean LeafGreen has them, every moved
pointer or call lands on a LeafGreen symbol, inside the patch, or in free space, and the ROM romtools
makes from the output IPS matches the checked result. Before a counted attempt, play the intro,
Pallet Town, Oak's lab, Route 1, Viridian's PokeCenter and Mart, and one wild battle.

## Not a gap

- **Presets:** every preset resolves per game. On LeafGreen, Recommended is Lead Details,
  Coverage and Boss Check, plus Faster LeafGreen once you've made it. On Sapphire it also includes
  Faster Sapphire, and on Ruby it includes Faster Ruby once you've made it.
- **Ruby speedchoice:** `camthesaxman/pokeruby-speedchoice` exists, but it's a 2017 beta with
  no release file, so there is nothing to catalog.
