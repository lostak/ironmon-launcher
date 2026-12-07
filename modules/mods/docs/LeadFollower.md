# Lead Follower

Your lead Pokemon walks one tile behind you in the overworld, the way it does in HeartGold/SoulSilver.

- **Games:** English Pokemon Ruby and Sapphire (v1.0, v1.1 and v1.2), Emerald, and FireRed and LeafGreen (v1.0 and v1.1), in BizHawk with the Ironmon Tracker. On Ruby and Sapphire the start menu is found by its task (the games have no start menu window id), so the follower still hides while it is open.
- **Ironmon:** purely cosmetic. It only reads game memory and draws on top of the screen, so it's fine in
  every ruleset and works with randomized seeds (the follower ROM hacks don't).
- **Looks:** uses the Tracker's own animated "Walking Pals" sprites: a walk cycle while moving, an idle pose
  when you stop, turning to face where it walks. If that icon set is missing it uses the normal icon.
- **Depth:** you're drawn in front of it when it's beside or above you, so a big Pokemon never covers your
  head or back; when it walks below you it's in front. It's an overlay, so it still draws over NPCs.
- **When it hides:** surfing or diving, battles, the start menu and other screens (bag, summary), the Tracker's own screens drawn over the game (log
  viewer, Game Over), and right
  after a warp until you take a step. It reappears behind you on your next step.
- **Turn it on:** enable "Lead Follower" in the Mods tab while BizHawk is closed.
- **Tuning:** it repaints the Tracker every 2 frames while moving. If BizHawk feels slow, add
  `Lead_Follower_RedrawEvery=4` under `[extconfig]` in the Tracker's Settings.ini (1 = smoothest, up to 10).

Made for this app (MIT). Code: `modules/mods/bundled/tracker/lead_follower/files/LeadFollower.lua`.
Developer notes: the "Following Pokemon" section of `modules/mods/INTEGRATION.md`.

## Game Boy games (Red, Blue, Gold, Silver, Crystal)

"Lead Follower (Game Boy)" does the same in the Gen 1 and Gen 2 games. Turn it on in the Mods tab with a
Gen 1/2 game selected; it starts with BizHawk the next time you launch a run. Your lead walks one tile
behind you at Game Boy size, hides in battle, while surfing and whenever a menu or text box would cover
it. Like the Gen 3 one, you stay in front of it unless it walks below you. It isn't for Yellow, where Pikachu already follows you. It uses the same Tracker sprites, so the
Ironmon Tracker folder needs to be there even though the Tracker itself doesn't run for these games.
