# Survival

Kaizo with 10 Pokecenter heals, held items on boss trainers and a few loosened rules.

## Games and setup

What the app does when it builds a seed for each game.

| Game | Status | What the app does |
| --- | --- | --- |
| Ruby | Adapted: uses Emerald's settings | Builds the 60% Source ROM once, randomizes each seed. |
| Sapphire | Adapted: uses Emerald's settings | Builds the 60% Source ROM once, randomizes each seed. |
| Emerald | Official | Builds the 60% Source ROM once, randomizes each seed. |
| FireRed | Official | Randomizes each seed. |
| LeafGreen | Official | Randomizes each seed. |
| Red | Official | Randomizes each seed in two passes. |
| Blue | Official | Randomizes each seed in two passes. |
| Yellow | Official | Randomizes each seed in two passes. |
| Gold | Unofficial | Builds the 60% Source ROM once, randomizes each seed. |
| Silver | Unofficial | Builds the 60% Source ROM once, randomizes each seed. |
| Crystal | Official | Applies the pseudo-fluctuating growth patch (you add the file), builds the 60% Source ROM once, randomizes each seed. |

## Rules for Gen 3 games

Every Gen 3 game. Each ruleset builds on the ones before it. Places and trainers that only one game has are under [Game notes](rules-survival.md#game-notes).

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
- **No uber-strong Pokemon.** No Pokemon with 599 BST or more. Evolving into 600+ BST is fine. A legendary favorite must be under 600 BST.
- **Stay in your weight class.** Catch only Pokemon at most 4 levels above your team's highest level.
- **No killing wild Pokemon.** Catch or kill becomes catch only: never fight wild Pokemon. Incidental explosions are fine.
- **Nemesis clause.** Pick one nemesis. You may kill it once per run in the wild and may never catch it. If it is one of the starters you must take the Pokemon that fights it, unless a favorite is offered; if both other starters are banned, take the nemesis. Evolving into it is fine.
- **Accidental kills in Kaizo.** Accidentally killing a Pokemon while scouting a pivot does not end the run, but you must pivot to a Pokemon from that route before leaving it, with no healing until you do.
- **Held item restriction.** Only these may be held: consumables such as berries or White Herb (Focus Sash is banned), evolution items only to evolve, and a Smoke Ball to run from wild battles. Banned items may be held in the first rival battle fight.
- **No healing stations in dungeons.** No Pokecenter-style heals inside dungeons. Story-forced heals are fine, but you may not go back for more.
- **No flutes.** Flute items may not be used to cure status.
- **Kaizo randomizer settings.** Static Pokemon get no level increase, 'Make Evolutions Easier' is off, trainers are forced fully evolved at level 30, and boss trainers get 3 extra Pokemon. (The settings files handle this; some settings don't exist in every generation.)
- **No relearner abuse.** The Move Relearner may not re-teach Sketch to a Pokemon that has already sketched a move.

### Survival adds

- **10 heal limit.** Heal at a Pokecenter (or healing NPC) at most 10 times in the main run, plus an 11th after the 8th badge. Heals before the first trainer battle (not counting the first rival fight) are free. Non-forced NPC heals in dungeons stay banned.
- **Start-off shopping.** You may buy up to 20 Potions before entering the first gym; normal shop rules apply after that.
- **Important trainers hold items.** Boss and important trainers get sensible held items. (The settings files handle this.) Remove any item you are not allowed to hold after the battle.
- **PP Up limit.** One PP Up per move. PP Max may not be used, but each may be sold and swapped for one Hyper Potion (or equal healing) or up to three status cures (no Full Restores), chosen all at once.
- **Flute favors.** Once per run, at a store, sell one flute of each color for a Super Potion or status item each; a full set of all five colors instead buys two Hyper Potions and five Full Heals. No Full Restores, and no further flute trades afterwards.
- **Favorite limits.** No legendaries and no 580+ BST Pokemon as favorites.
- **No excessive stalling.** At most 5 turns per battle may be wasted with balls or non-consumed items (wasting turns for a doubles partner is exempt).
- **Banned abilities.** At 400 BST or more these abilities are banned: Huge Power, Pure Power, Battle Armor, Shell Armor, Parental Bond, Protean, Fur Coat, Magic Guard. Evolving into one of them means that Pokemon can no longer be used. *(Replaces "Banned abilities".)*
- **Gym Leader TMs.** Gym Leader TMs are always learnable, and a TM held by your starter may be taught too. All other TMs and tutors stay banned, pivots included. *(Replaces "No random TMs".)*
- **Healing outside gyms.** Outside gyms and the Elite 4, HP, status and PP items may be used outside battle. Inside a gym or the Elite 4, heal only in battle. Dojos count as gyms. *(Replaces "No healing items outside battle".)*
- **Cut a move, hold any item.** A Pokemon that knows Cut may hold any previously banned item except Lucky Egg and Everstone. Cut may be used in battle and can never be forgotten. No farming wild Pokemon to heal with Leftovers or Shell Bell.
- **Certain healing moves allowed.** Moves that heal by damaging the foe (Giga Drain, Leech Seed) and moves that only cure status (Aromatherapy, Refresh) are allowed in trainer battles only. Pure healing moves (Softboiled, Morning Sun, Wish) and Pain Split stay banned. Spore and Assist stay banned. *(Replaces "Banned moves".)*
- **Elite 4: no boosting items.** From the Elite 4 on, no X items, Dire Hit, Guard Spec and similar, except consumable held items.
- **Elite 4: no excessive setup.** From the Elite 4 on, one non-attacking stat-boosting move, used once per fight.

## Rules for Gen 1 and 2 games

Every Gen 1 and 2 game. Rules for things these games don't have, such as abilities, are left out.

### From Standard

- **Play a randomized game.** Pokemon, movesets and items are randomized, and trainer and wild Pokemon levels are raised 50%. The app uses the official settings.
- **One Pokemon per route.** Catch or kill one Pokemon per route; the rest of your EXP comes from trainers.
- **Permadeath.** A Pokemon that faints is dead: release it or box it for good. An item it was holding is lost with it.
- **Game over on a wipe.** When every Pokemon in your party has fainted, the run is over. Start again on a new seed.
- **No shopping.** Buy only Poke Balls and Repels. Everything else must be found or given by NPCs. Don't get an NPC like Mom to buy items for you, and don't buy items to trade them for others.
- **Random starter.** Pick your starter at random before looking. Favorites clause: you may take one of your 3 favorite Pokemon if it is offered (at most one legendary favorite).
- **No legendaries.** Don't catch or use legendary or mythical Pokemon. If your Pokemon evolves into one, you may keep using it.
- **No stealing from wild Pokemon.** Don't deliberately steal items from wild Pokemon. Stealing from trainers is fine. If you steal from a wild Pokemon you don't catch in that battle, throw the item away.
- **No redos.** Don't re-fight trainers by any means, and don't pick up a respawning item more than once.
- **Shiny clause.** You may kill a shiny for EXP as a bonus, on top of the route's one catch or kill. Don't raise the shiny rate in the randomizer.
- **Don't give up without a fight.** No resetting a seed before the first battle.
- **Talk to Mom.** Talk to your mother before you leave home.

### From Ultimate

- **No HM moves in battle.** HM moves can be used in the field only.
- **No way out.** Once you enter a gym or Dojo you cannot leave until every trainer in it is beaten.
- **One-shot dungeons.** Enter each dungeon (cave, hideout or building with trainers) once, unless the story makes you go back. Forests are not dungeons.
- **Six Pokemon total.** You may obtain 6 Pokemon in the whole run. HM friends may be caught only once 5 of the 6 are lost, and only for HM use outside battle.
- **Fluctuating growth.** All Pokemon use one growth rate and legendaries use Slow, so nothing evolves into a legendary early.
- **Set battle style.** Battle style must be Set (no free switch after a KO).
- **Let your friends grow.** Never cancel an evolution with B or an Everstone.

### From Kaizo

- **One Pokemon at a time.** Use one Pokemon at a time; HM friends are the only extras. To pivot to a wild Pokemon, commit to it when you catch it, before you check its stats. HM friends give no other advantage: never in battle, not even for an ability like Pickup. Losing your Pokemon ends the run.
- **No random TMs.** No TMs or move tutors except the TMs given by Gym Leaders.
- **Stay in your weight class.** Catch only Pokemon at most 4 levels above your highest level.
- **Banned moves.** No healing moves (Recover, Softboiled, Mega Drain, Leech Life, Leech Seed, Dream Eater, Giga Drain, Milk Drink, Moonlight, Morning Sun, Synthesis, Rest and similar), not even at full health, and no Spore. A banned move called through Metronome or copied with Mimic is fine. Allowed in the first rival battle only.
- **Catch only.** No killing wild Pokemon; you may only catch them.
- **Nemesis Clause.** Pick one Pokemon as your nemesis. You may never catch it, but once per run you may kill it in the wild. If it is one of the starters, take the starter that would fight it (if that one isn't banned), unless a favorite is offered. Using a Pokemon that evolves into your nemesis is fine.
- **Accidental kills.** If you KO a wild Pokemon while scouting, you must pivot to a Pokemon from that route before leaving, and you can't heal until you have. *(Replaces "Accidental kills".)*
- **No healing items outside battle.** No HP, PP or status healing items outside battle. PP Up and PP Max are fine.
- **No heals in dungeons.** No Pokemon Center or bed heals inside dungeons (forced story heals are fine).
- **No flutes.** Don't use any flute item (like the Poke Flute) to cure status.
- **Settings.** Static Pokemon get no level increase, no Make Evolutions Easier, trainers are forced fully evolved at level 30.

### Survival adds

- **10 heals.** You may heal at a Pokemon Center (or equivalent) 10 times, plus a bonus 11th after the 8th badge. Heals before the first trainer battle (not counting the rival) are free.
- **Start shopping.** You may buy 20 Potions before the first gym.
- **PP Up.** One PP Up per move. PP Max can't be used, but each one can be sold to buy a Hyper Potion (or the same healing in other potions, such as 4 Super Potions) or up to 3 status healers (not Full Restores), chosen there and then.
- **Evolutionary Stone Favors.** Replaces Flute Favors. Once per run, sell evolution stones at a shop: each buys one Super Potion or one status healer, and a full set of 5 different stones (see the game rules) buys 2 Hyper Potions and 5 Full Heals.
- **Favorite limits.** No legendary favorites and no favorites with 580+ BST.
- **No excessive stalling.** At most 5 turns per battle spent throwing balls or using items that aren't sacrificed.
- **Gym TMs.** Gym Leader TMs may be taught. Healing inside gyms and the Elite Four is allowed only during battle.
- **Some healing moves allowed.** In trainer battles only, moves that hurt the foe to heal you (Leech Seed, Giga Drain, Mega Drain, Leech Life, Dream Eater) and moves that only cure status are allowed. Moves that heal without hurting the foe (Recover, Softboiled, Milk Drink, Morning Sun, Rest...) and Pain Split stay banned, and no healing moves in wild battles.
- **Final bosses.** Against the Elite Four and final bosses: no stat-boosting items, and one non-attacking stat-boosting move per fight.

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
- **No early Sevii Islands.** Do not travel to the Sevii Islands with Bill before beating the Elite 4.
- **Weak Pokemon may visit Sevii.** At 499 BST or less, the Sevii Islands are legal, but only straight after leaving Blaine's gym when Bill offers. No Pokecenter heals from leaving Cinnabar until you are done there, no returning afterwards; the Move Relearner is allowed.
- **Rival fights.** The S.S. Anne and Pokemon Tower rival fights are not forced straight away, but Pokemon Tower must then be done in one go after getting the Silph Scope.

### Red, Blue and Yellow

- **Win condition.** Beat the Champion (your rival) after the Elite Four.
- **Gyms and bosses.** Gyms (usual order): Brock, Misty, Lt. Surge, Erika, Koga, Sabrina, Blaine, Giovanni. Elite Four: Lorelei, Bruno, Agatha, Lance, then the Champion (your rival).
- **Banned items.** Gen 1 has no held items, so there are no banned held items.
- **Play Yellow.** Yellow is recommended over Red and Blue: Brock is easier, later gyms are tougher. The settings strings were made on Yellow.
- **One drink for Saffron.** You may buy one Fresh Water (or Soda Pop/Lemonade), only to give to the Saffron gate guard, never to heal.
- **Early Saffron.** If a random drink lets you into Saffron early, you may collect items and fight non-story trainers there, but may not skip Rock Tunnel, enter the Game Corner, Lavender Town or Celadon Gym, or buy a drink to replace the one you used.
- **No Force Change.** The Force Change evolution setting is off (so Dratini can't jump straight to Dragonite).
- **Two randomizer passes.** Gen 1 has no fluctuating EXP curve, so each seed is made with PART 1 then PART 2 (Medium Slow to Slow), or with a pseudo-fluctuating patch plus PART 1 only.
- **Random starter.** Your starter is always chosen at random. No favorites in Gen 1 Kaizo, Survival or Super Kaizo.
- **480 BST cap.** Pokemon over 480 BST are banned: Dragonite, Articuno, Zapdos, Moltres, Mew, Mewtwo. Reroll if your starter is one.
- **Trapping moves for weak Pokemon.** Wrap, Bind, Fire Spin and Clamp are legal only for a Pokemon with 351 BST or lower that can still evolve.
- **Rival fights first.** Fight the rival on the S.S. Anne and in Pokemon Tower before doing anything else there (a Pokemon Center visit is fine).
- **Dungeons.** Mt. Moon, Diglett's Cave, S.S. Anne, Rock Tunnel, Game Corner + Rocket Hideout, Pokemon Tower, Silph Co., Seafoam Islands, Victory Road.
- **HM friend.** If Roar or Whirlwind drags your HM friend in, switch back immediately. You may box the HM friend when it isn't needed.
- **Allowed glitches.** The Kaizo list plus Toxic counter glitches with Leech Seed or Rest.
- **HM 01, Buddy Has Fun.** Replaces Cut a Move, Hold Any Item (Gen 1 has no held items): if your lead knows Cut, in a gym or the Elite Four you may lead with your HM friend (a Route 1 catch) for one free item turn, then let it faint or switch back. It can't be revived without spending a heal.
- **No extra boss Pokemon.** The randomizer can't add Pokemon to Gen 1 boss trainers, so that Kaizo setting doesn't apply.
- **Stone set.** For Evolutionary Stone Favors, the full set is Fire, Water, Thunder, Leaf and Moon.
- **Why two passes.** The single growth rate is why Gen 1 seeds take two randomizer passes (or the pseudo-fluctuating patch).

### Gold and Silver

- **Win condition.** Beat Red at the top of Mt. Silver.
- **Gyms and bosses.** Johto gyms (usual order): Falkner, Bugsy, Whitney, Morty, Chuck, Jasmine, Pryce, Clair. Elite Four: Will, Koga, Bruno, Karen, then Champion Lance. Kanto gyms: Brock, Misty, Lt. Surge, Erika, Janine, Sabrina, Blaine, Blue. Then Red on Mt. Silver.
- **Play Crystal.** The strings were made for Crystal 1.1 and need the pseudo-fluctuating growth patch first. Gold and Silver have no patch, so their seeds may not be fully Ironmon-legal.
- **Rock Smash is an HM.** Keep Field Move TMs is on, so the Rock Smash TM counts as an HM.
- **Changing the clock.** You may change the game's time for events that happen on specific days.
- **No berry trees.** Berry trees are off limits.
- **60% level boost.** Kaizo and Survival use a 60% level boost. The randomizer caps at 50%, so a 60% source ROM is made once from your ROM with an extra settings string, and every seed is randomized from that.
- **Banned items.** Lucky Egg and Sacred Ash are banned. A banned item may be held only during the first rival battle.
- **More banned items.** Leftovers and Everstone are also banned (the first rival battle exception still applies).
- **599 BST cap.** No Pokemon with 599 or more BST; evolving into one is fine. A legendary favorite must be under 600 BST.
- **Held items.** Only consumable held items (like Berries), evolution items held to evolve, and a Smoke Ball for running from wild battles. The first rival battle exception still applies.
- **Cut a move, hold any item.** Teach Cut and you may hold any banned item except Lucky Egg and Everstone; Cut may be used in battle. You can swap the item but never forget Cut. No farming wild Pokemon for Leftovers healing.
- **Important trainers hold items.** Boss and important trainers' Pokemon get held items (randomizer: Sensible Items). If you steal one you aren't allowed to hold, take it off once the battle ends.
- **Thief.** Using Thief on wild Pokemon counts as stealing.
- **Kanto heals.** Beating the Elite Four gives 7 more heals for Kanto.
- **Stone set.** For Evolutionary Stone Favors, a full set is 5 unique stones from Fire, Water, Thunder, Leaf, Sun and Moon.

### Crystal

- **Win condition.** Beat Red at the top of Mt. Silver.
- **Gyms and bosses.** Johto gyms (usual order): Falkner, Bugsy, Whitney, Morty, Chuck, Jasmine, Pryce, Clair. Elite Four: Will, Koga, Bruno, Karen, then Champion Lance. Kanto gyms: Brock, Misty, Lt. Surge, Erika, Janine, Sabrina, Blaine, Blue. Then Red on Mt. Silver.
- **Play Crystal.** The strings were made for Crystal 1.1 and need the pseudo-fluctuating growth patch first. Gold and Silver have no patch, so their seeds may not be fully Ironmon-legal.
- **Rock Smash is an HM.** Keep Field Move TMs is on, so the Rock Smash TM counts as an HM.
- **Changing the clock.** You may change the game's time for events that happen on specific days.
- **No berry trees.** Berry trees are off limits.
- **60% level boost.** Kaizo and Survival use a 60% level boost. The randomizer caps at 50%, so a 60% source ROM is made once from your ROM with an extra settings string, and every seed is randomized from that.
- **Banned items.** Lucky Egg and Sacred Ash are banned. A banned item may be held only during the first rival battle.
- **More banned items.** Leftovers and Everstone are also banned (the first rival battle exception still applies).
- **599 BST cap.** No Pokemon with 599 or more BST; evolving into one is fine. A legendary favorite must be under 600 BST.
- **Held items.** Only consumable held items (like Berries), evolution items held to evolve, and a Smoke Ball for running from wild battles. The first rival battle exception still applies.
- **Cut a move, hold any item.** Teach Cut and you may hold any banned item except Lucky Egg and Everstone; Cut may be used in battle. You can swap the item but never forget Cut. No farming wild Pokemon for Leftovers healing.
- **Important trainers hold items.** Boss and important trainers' Pokemon get held items (randomizer: Sensible Items). If you steal one you aren't allowed to hold, take it off once the battle ends.
- **Thief.** Using Thief on wild Pokemon counts as stealing.
- **Growth patch.** The single growth rate is why Crystal needs the pseudo-fluctuating growth patch.
- **Kanto heals.** Beating the Elite Four gives 7 more heals for Kanto.
- **Stone set.** For Evolutionary Stone Favors, a full set is 5 unique stones from Fire, Water, Thunder, Leaf, Sun and Moon.

## Sources

The rules are paraphrased from the official IronMon rules at [ironmon.gg](https://ironmon.gg) (checked 2026-12-04). Where this page and ironmon.gg disagree, ironmon.gg wins. See [Rulesets at a glance](rules-overview.md#sources) for the links.
