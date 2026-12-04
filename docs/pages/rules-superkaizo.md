# Super Kaizo

Kaizo with Smart AI trainers, 6-Pokemon gym leaders and a forced pivot to a new Pokemon mid-game.

> **Unofficial.** The creator calls it an unofficial, experimental ruleset; the rules gist only links to it.

## Games and setup

What the app does when it builds a seed for each game.

| Game | Status | What the app does |
| --- | --- | --- |
| Ruby | Not available | No Smart AI patch exists for this game, so the app doesn't offer it. |
| Sapphire | Not available | No Smart AI patch exists for this game, so the app doesn't offer it. |
| Emerald | Unofficial | Applies the Smart AI patch (you add the file), builds the 60% Source ROM once, randomizes each seed. |
| FireRed | Unofficial | Applies the Smart AI patch (you add the file), randomizes each seed. |
| LeafGreen | Unofficial | Applies the Smart AI patch (you add the file), randomizes each seed. |

Super Kaizo is a Gen 3 ruleset: the app doesn't offer it for Gen 1 and 2.

## Rules for Gen 3 games

Every Gen 3 game. Each ruleset builds on the ones before it. Places and trainers that only one game has are under [Game notes](rules-superkaizo.md#game-notes).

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

- **One Pokemon at a time.** Use only one Pokemon; HM friends are the only extras. To pivot, commit to the new Pokemon when you catch it, before checking its stats. HM friends give no other advantage, not even an ability like Pickup.
- **No random TMs.** No TMs or move tutors except the TMs given for beating Gym Leaders.
- **No uber-strong Pokemon.** No Pokemon with 599 BST or more. Evolving into 600+ BST is fine. A legendary favorite must be under 600 BST.
- **Stay in your weight class.** Catch only Pokemon at most 4 levels above your team's highest level.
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

### Super Kaizo adds

- **Smart AI.** Every trainer has Smart AI. This needs a Smart AI ROM patch applied to the clean ROM before randomizing.
- **Trainer held items.** Every trainer holds sensible items; consumables only. (The settings files handle this.)
- **6 Pokemon gym leaders.** Every Gym Leader has 6 Pokemon. (The settings files add 5 to boss trainers, capped at 6.)
- **Mid-game pivot.** Around mid-game (where, depends on the game: see your game's rules) you must switch to a new Pokemon and beat the game with it. Only a Pokemon that has beaten a Gym Leader may enter the Safari Zone. Catch up to 3 candidates (a 4th if it is a favorite), try them out, then settle on one that differs from every Pokemon you used before. After settling you may re-enter each dungeon once more, and you may teach one of the 3 Safari Zone TMs to it.
- **Hidden items banned.** Hidden items are banned except inside dungeons and caves and in the early game (where the cut-off is, depends on the game: see your game's rules). Step items are always banned.
- **More banned abilities.** Battle Armor, Shell Armor and Magic Guard are banned. Pickup is allowed but its items must be tossed. No Guard is allowed but not with OHKO moves or accuracy-checked sleep moves. Poison Heal is allowed but do not get poisoned by wild Pokemon on purpose.
- **No battle items after 8 badges.** Once you have 8 badges, X items, Guard Spec and Dire Hit are banned in all battles.
- **No setup against bosses.** Against Gym Leaders, the Elite 4 and the final trainer, pure non-damaging, non-temporary setup moves (Swords Dance, Focus Energy, Defense Curl) are banned. Moves like Rage, Charge Beam or Light Screen are fine.
- **Draining attacks allowed.** Damaging moves that drain HP (Giga Drain) are allowed, but no healing off wild Pokemon. Non-attacking heals (Pain Split, Leech Seed and the rest) stay banned, as do Spore and Assist. *(Replaces "Banned moves".)*
- **One HM friend before the pivot.** Only one HM friend before the mid-game pivot. You may check its moves by teaching it a legal TM or HM, but do not look at its stats.
- **No legendary favorites.** Favorites may not be legendaries.

## Game notes

Rules and details for one game only. Everything above applies to every game.

### Emerald

- **Win condition.** Beat the Elite Four, then Steven in Meteor Falls (no other trainers in between).
- **Not dungeons.** Rusturf Tunnel and Fiery Path are not dungeons and may be re-entered any time.
- **Dungeons.** All caves (Granite Cave, Shoal Cave...), every building with trainers (Seashore House, Trick House...), Mt. Chimney while the villain team is there (Team Magma in Ruby and Emerald, Team Aqua in Sapphire), the Abandoned Ship, and Meteor Falls (in Emerald, except the final return for Steven).
- **No berry trees.** No picking berries from berry trees.
- **Slateport after badge 2.** Do not go to Slateport until you have the 2nd badge.
- **One HM friend for Tate & Liza.** Bring at most one HM friend into Gym 7. If it faints before the leader, deposit and withdraw it at a PC to revive it.
- **No Wattson quest TM.** Only the 8 TMs handed over right after beating Gym Leaders may be used; Wattson's extra quest TM is not allowed.
- **early hidden items.** Hidden items before entering Gym 1 may be picked up.
- **Seashore House banned.** The Seashore House (soda shack) is banned.
- **Trick House.** The Trick House is banned until after the Safari Zone pivot.
- **Safari pivot.** The mid-game pivot happens in the Lilycove Safari Zone, with the same rules as FireRed/LeafGreen; Pokeblocks are banned. The creator marks this as a work in progress and allows forcing a pivot before surfing east of Route 118 instead.

### FireRed and LeafGreen

- **Win condition.** Beat the Elite Four and the Champion.
- **S.S. Anne rival first.** Fight the rival on the S.S. Anne before any other trainer there.
- **Lavender rival.** On your first visit you must fight the rival to leave Lavender Town (come back later for story progress).
- **early hidden items.** Hidden items before Mt. Moon may be picked up.
- **Misty right after Nugget Bridge.** Do Misty's gym immediately after getting the Nugget on Nugget Bridge.
- **Erika before the hideout.** Beat Erika's gym before entering the Rocket Hideout.
- **S.S. Anne.** On the S.S. Anne fight only the rival (for Cut).
- **Safari pivot.** The mid-game pivot happens in the Fuchsia Safari Zone; you may leave and come back to check moves.
- **Sevii for the relearner.** After beating Blaine you may visit Sevii (talk to Bill in the Cinnabar Pokecenter) to use the Move Relearner. Toss any items found there except Bill's quest rewards (Full Restore, Iapapa Berry). Fight trainers only on Island Three, and once you start, treat Sevii as a dungeon: no Pokecenter until you leave.

## Sources

The rules are paraphrased from the official IronMon rules at [ironmon.gg](https://ironmon.gg) (checked 2026-12-04). Where this page and ironmon.gg disagree, ironmon.gg wins. See [Rulesets at a glance](rules-overview.md#sources) for the links.
