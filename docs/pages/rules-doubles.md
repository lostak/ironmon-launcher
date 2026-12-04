# Kaizo Doubles

Kaizo where every trainer battle is a 2v2 double battle.

> **Note.** Listed in the settings gist as a Kaizo variant; its rules are marked as a work in progress there.

## Games and setup

What the app does when it builds a seed for each game.

| Game | Status | What the app does |
| --- | --- | --- |
| Ruby | Adapted: uses Emerald's settings | Randomizes each seed. |
| Sapphire | Adapted: uses Emerald's settings | Randomizes each seed. |
| Emerald | Official | Randomizes each seed. |
| FireRed | Official | Randomizes each seed. |
| LeafGreen | Official | Randomizes each seed. |

Kaizo Doubles is a Gen 3 ruleset: the app doesn't offer it for Gen 1 and 2.

## Rules for Gen 3 games

Every Gen 3 game. Each ruleset builds on the ones before it. Places and trainers that only one game has are under [Game notes](rules-doubles.md#game-notes).

### From Standard

- **Randomize the game.** Pokemon, movesets and items are randomized, and trainer and wild Pokemon levels are raised by 50%.
- **Catch or kill one per route.** You may catch OR kill one Pokemon per route, not necessarily the first one you see. All other EXP comes from trainers.
- **Permadeath.** A Pokemon that faints must be released or stored, no exceptions. An item it was holding is lost with it.
- **Game over.** When every party Pokemon has fainted the run is over; start again on a newly randomized game.
- **No shops.** Use only items you find or that NPCs give you. Shops are off limits except for Poke Balls and Repels. Don't get an NPC (such as Mom) to buy items for you, and don't buy items to trade them for others (such as Poke Balls for a Full Restore).
- **Random starter.** Pick the starter at random before looking at the options.
- **No legendaries.** No legendary, sub-legendary or mythical Pokemon, except one legendary allowed on your favorites list. Pseudo-legendaries are fine. If the random starter is banned, pick another starter. Evolving into a legendary is fine.
- **Favorites clause.** You may skip the random starter pick only if one of your 3 favorite Pokemon is offered.
- **Banned items.** Lucky Egg and Sacred Ash are banned. Banned held items may be held during the first rival battle only.
- **Stolen items.** Do not deliberately steal items from wild Pokemon (Thief, Covet and the like). Stealing from trainers is fine; throw away anything stolen from a wild Pokemon you did not catch.
- **Accidental kills and catches.** If you accidentally kill a Pokemon while trying to catch it, that route gives no catch or kill. An unwanted catch may be deposited immediately without looking at it. You may throw balls to scout moves or when you cannot run.
- **No redos.** No re-fighting trainers (VS Seeker or otherwise) and no picking up respawning items more than once.
- **Shiny clause.** A shiny may be killed for EXP as a bonus, on top of that route's catch or kill. Do not raise the shiny rate in the randomizer.
- **Don't give up without a fight.** No resetting before the first battle because you dislike the starter. After that, resets are fine.
- **Don't be rude.** Talk to Mom when you start the game.

### From Ultimate

- **No HM moves.** HM moves may not be used in battle.
- **No way out of gyms.** Once you enter a gym or dojo you may not leave until every trainer in it is beaten.
- **One-shot dungeons.** Each dungeon may be entered once unless the story forces a revisit. Dungeons are hideouts, caves and buildings with trainers; forests are not dungeons.
- **6 Pokemon total.** You may obtain only 6 Pokemon in the whole run.
- **HM friends.** Only once 5 of your 6 Pokemon are lost may you catch extra Pokemon as HM friends, used only for HMs outside battle. If one is dragged into battle (Roar, Whirlwind), switch it out at once. A fainted HM friend need not be released. An HM friend may give no other advantage.
- **Fluctuating growth.** Every Pokemon uses the Fluctuating growth rate; legendaries use Slow. (The randomizer settings handle this.)
- **More banned items.** Leftovers, Soul Dew and Everstone are also banned (the first rival battle exception still applies).
- **Set battles only.** Use the 'Set' battle style in the in-game options.
- **Let your friends grow.** Never cancel an evolution or use an Everstone.

### From Kaizo

- **No random TMs.** No TMs or move tutors except the TMs given for beating Gym Leaders.
- **No uber-strong Pokemon.** No Pokemon with 599 BST or more. Evolving into 600+ BST is fine. A legendary favorite must be under 600 BST.
- **Stay in your weight class.** Catch only Pokemon at most 4 levels above your team's highest level.
- **Banned moves.** All healing moves (Recover, Milk Drink, Drain Punch, Leech Seed, Refresh, Aromatherapy and so on), Spore and Assist are banned, even at full HP. They may still be called through Metronome or copied with Mimic. A starter may use them in the first rival battle only.
- **Banned abilities.** No physical moves while having Huge Power or Pure Power (special moves are fine). Does not apply at 399 BST or less, or 400-410 BST if it will evolve. Allowed in the first rival battle; otherwise swap Pokemon if you cannot avoid it.
- **No killing wild Pokemon.** Catch or kill becomes catch only: never fight wild Pokemon. Incidental explosions are fine.
- **Nemesis clause.** Pick one nemesis. You may kill it once per run in the wild and may never catch it. If it is one of the starters you must take the Pokemon that fights it, unless a favorite is offered; if both other starters are banned, take the nemesis. Evolving into it is fine.
- **Accidental kills in Kaizo.** Accidentally killing a Pokemon while scouting a pivot does not end the run, but you must pivot to a Pokemon from that route before leaving it, with no healing until you do.
- **No healing items outside battle.** No HP, status or PP restoring items outside battle. PP Up and PP Max may be used.
- **Held item restriction.** Only these may be held: consumables such as berries or White Herb (Focus Sash is banned), evolution items only to evolve, and a Smoke Ball to run from wild battles. Banned items may be held in the first rival battle fight.
- **No healing stations in dungeons.** No Pokecenter-style heals inside dungeons. Story-forced heals are fine, but you may not go back for more.
- **No flutes.** Flute items may not be used to cure status.
- **Kaizo randomizer settings.** Static Pokemon get no level increase, 'Make Evolutions Easier' is off, trainers are forced fully evolved at level 30, and boss trainers get 3 extra Pokemon. (The settings files handle this; some settings don't exist in every generation.)
- **No relearner abuse.** The Move Relearner may not re-teach Sketch to a Pokemon that has already sketched a move.

### Kaizo Doubles adds

- **Double battles only.** Every trainer battle is a double battle. If either of your two Pokemon faints, the run is over.
- **Two pivots per route.** You use two Pokemon and may pivot twice per route, including to the same species twice. *(Replaces "One Pokemon at a time".)*
- **Two different Pokemon.** Your two Pokemon must be different species; becoming the same species through evolution is allowed.
- **No shared moves.** A move both Pokemon know may not be used by either until one forgets it.
- **Dark Void banned.** Dark Void is banned.
- **Doubles settings.** EXP curve Medium Slow, double battle mode on, +1 Pokemon for important and regular trainers, +3 for bosses. (The settings files handle this.)

## Game notes

Rules and details for one game only. Everything above applies to every game.

### Ruby and Sapphire

- **Win condition.** Beat the Elite Four (Champion Steven).
- **Not dungeons.** Rusturf Tunnel and Fiery Path are not dungeons and may be re-entered any time.
- **Dungeons.** All caves (Granite Cave, Shoal Cave...), every building with trainers (Seashore House, Trick House...), Mt. Chimney while the villain team is there (Team Magma in Ruby and Emerald, Team Aqua in Sapphire), the Abandoned Ship, and Meteor Falls (in Emerald, except the final return for Steven).
- **No berry trees.** No picking berries from berry trees.
- **Slateport after badge 2.** Do not go to Slateport until you have the 2nd badge.
- **One HM friend for Tate & Liza.** Bring at most one HM friend into Gym 7. If it faints before the leader, deposit and withdraw it at a PC to revive it.
- **No Wattson quest TM.** Only the 8 TMs handed over right after beating Gym Leaders may be used; Wattson's extra quest TM is not allowed.

### Emerald

- **Win condition.** Beat the Elite Four, then Steven in Meteor Falls (no other trainers in between).
- **Not dungeons.** Rusturf Tunnel and Fiery Path are not dungeons and may be re-entered any time.
- **Dungeons.** All caves (Granite Cave, Shoal Cave...), every building with trainers (Seashore House, Trick House...), Mt. Chimney while the villain team is there (Team Magma in Ruby and Emerald, Team Aqua in Sapphire), the Abandoned Ship, and Meteor Falls (in Emerald, except the final return for Steven).
- **No berry trees.** No picking berries from berry trees.
- **Slateport after badge 2.** Do not go to Slateport until you have the 2nd badge.
- **One HM friend for Tate & Liza.** Bring at most one HM friend into Gym 7. If it faints before the leader, deposit and withdraw it at a PC to revive it.
- **No Wattson quest TM.** Only the 8 TMs handed over right after beating Gym Leaders may be used; Wattson's extra quest TM is not allowed.

### FireRed and LeafGreen

- **Win condition.** Beat the Elite Four and the Champion.
- **S.S. Anne rival first.** Fight the rival on the S.S. Anne before any other trainer there.
- **Lavender rival.** On your first visit you must fight the rival to leave Lavender Town (come back later for story progress).
- **No early Sevii Islands.** Do not travel to the Sevii Islands with Bill before beating the Elite 4.

## Sources

The rules are paraphrased from the official IronMon rules at [ironmon.gg](https://ironmon.gg) (checked 2026-12-04). Where this page and ironmon.gg disagree, ironmon.gg wins. See [Rulesets at a glance](rules-overview.md#sources) for the links.
