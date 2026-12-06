Bunny Must Randomize v1.0 / Archipelago Client
===================================================

START HERE
----------
1. Extract the ENTIRE ZIP into a writable folder.
2. Double-click Bunny Must Randomize v1.0.exe. No Python or dependency installation needed.
3. Browse to your original supported Bunny Must Die game folder and Validate.

Windows 10/11, 64-bit. Keep App beside the EXE. Do not run from inside the ZIP.
The original game executable and vanilla save are not modified. The game files
must already be installed; this download does not contain the game executable.

The tabs are Randomizer, Boss Rush, Create YAML, Archipelago, Debug / Grants, and Entrance Test.
AP Test and the separate log tabs have been removed. AP Console remains on the
Archipelago page. Logs are still recorded for troubleshooting.

BOSS RUSH
---------
Type debug in the launcher to reveal Debug / Grants and Entrance Test.

Open Boss Rush, enter a seed or click Randomize, then select Start / Resume. Choose Bunny or
Chelsea in the game. Randomize Boss Order works with either difficulty.
DeChronus closes Chelsea's sequence in the original sealed arena. After Bunny defeats her last boss, either exit leads to Room 82.

The four pickups from left to right are an item or consumable, health,
time or mana, and a weapon or attack upgrade. Chelsea reaches attack levels 4, 6 and 8 with three attack picks. Bunny gets one seeded weapon offer per round, excluding Roppongi Missiles. It stays in place. Easy gives two choices, a native save point and starting Gears
for Bunny or Ladder for Chelsea. Hard gives one choice. Walk right to fight. The arena doors close when the fight starts.
Crossing either exit before victory sends you back to the same arena. After
victory, either exit leads to the next rewards or the campaign ending.

Boss Rush keeps its maps and attempt records under Data/Boss_Rush. All launcher modes share the four native save slots and display settings.
Easy stores earned rewards and boss progress in the launcher for each attempt, character and native file. Select the same file to resume in the hub. The Easy save point restores resources. A hitless boss victory adds one pick to the following shop. Bunny can equip any weapon unlocked this run from the Boss Rush tab. Picking up a Chelsea Elixir recharges her entire Elixir pool.
Changing settings or retrying after a Hard death starts a fresh attempt.
Queue New Game applies the selected settings when you next cross a doorway or select a file from the game menu,
returns you to the hub at round one and resets your inventory, health and time
or mana. Bunny's seeded backup weapon appears if the primary is equipped.

CHELSEA VERTICAL ENTRANCE TEST
-----------------------------
Open Entrance Test, select Chelsea, launch the test game and load a Chelsea save.
Selecting a numbered pair arms the next normal doorway to take you to the lower
room's upward opening. Cross the selected openings in either direction repeatedly.
Room 14 lands at E1 and returns through either E1 or E2. Room 43 lands at
Arrival 1 and returns through E3. Each appears once per partner.
Other exits keep their usual destinations after staging. Changing pair stages again.
At zero offsets, an upward crossing lands 96 units above the bottom edge, or 64 at Room 26 E2.
Offsets are local coordinate adjustments for each landing. Apply offsets / stage
again activates edits. Test notes and offsets are saved by pair and included in
Export catalog + notes. Disarm returns the test game to ordinary routing.

UPDATING FROM AN OLDER CLIENT
----------------------------
Close the game and ALL old launcher windows. Back up your current launcher
folder. Copy Bunny Must Randomize v1.0.exe, App, APWorld and this README into that folder.
Launch the new EXE and confirm 1.8.23 in the title. Version 1.5 shuffled maps
use generator v8. Resume an older shuffled map in its original launcher.
Use Recent Seeds to restore the local settings, then select your native slot in the game.
On first use, the launcher can copy the matching older save into the shared
four slots. Other old saves remain in their original folders.

At first launch, old saves, session journals, settings and runtime folders move
into Data. Old launcher code/batch files are archived in Data/Legacy_Install;
they are preserved but no longer clutter the launch folder. Old AP Test saves
are preserved as archives; the client no longer offers AP Test. If both old and
new copies of a progress folder exist, migration stops instead of merging or
overwriting them. Keep both copies and resolve the conflict before launching.

Only one updated launcher can use an installation at a time. Client_State holds
its installation lock. Most user data lives in Data:
  Mode_Saves: previous-version disk saves. Each mode had its own native
  save filename in 1.8.7. All launcher modes now use bmd_rand.cfg on disk and in Steam Remote Storage. Vanilla uses bmd_data.cfg.
  AP_Sessions: separate seed/team/slot receipt journals and previous-version saves.
  Local_Save: the preserved shared save from older map-Off runs.
  Local_Seeds: previous-version local saves.
  Local_Maps: seed-specific tracker history and previous-version shuffled-map saves.
  Entrance_Test: separate entrance-testing save, notes and test history.
  Runtime: the isolated patched game copy.
  Generated: local seed manifests and spoilers.
  Players: exported YAML files.
  Logs: debug, checks, AP console and startup/error logs.

For future updates, preserve Data and copy in the new EXE/App/APWorld files.
Close the game normally before closing the client. Native in-game saving is
still necessary; the launcher does not invent a save of your current room.

LOCAL RANDOMIZER
----------------
Recent Seeds restores local settings. Counts show the highest observed item total in each campaign. Delete removes only the history entry.

Items defaults to Vanilla, which keeps every pickup at its original
location in both campaigns. Either item setting works with Map Off, Full
Completion, or Truly Random. Map Off uses the original connections.
Full Completion with vanilla items shuffles connections from validated layouts
and checks the resulting paths with the original items in place.
Local Weapons defaults to Vanilla. Shuffle by Type replaces each standard Bunny
weapon everywhere with a different type. Counts follow the original torch
locations. Randomize Each Spawn rolls each weapon torch independently once per
seed. Repeat visits keep that assignment. Ordinary torches keep their drops.
Each local seed applies the same settings to both campaigns. Choose either character in-game. Easy Bunny randomized items start with Gears
of the Past. Original-map randomized pickups use the vanilla route rules.

CHELSEA MAP RANDOMIZER
----------------------
With Easy, shuffled maps and shuffled items, Room 0 holds Ladder or Grenade. The next
reachable reward supplies its first mana. Wrath requires two mana upgrades.
Full Completion places the boss arenas on the route to the ending. All 87 rooms
must be reachable, and the generator traces a route collecting all 50 pickups.
Easy favors earlier bosses first. Hard shuffles their order. Ordinary Chelsea
orb walls can be destroyed from either side with the matching power.

Truly Random requires a playable route from spawn to the ending with the chosen
item settings. Bosses, switches, pickups and whole rooms can be optional.
With Map Off, randomized items use the original-map rules.

Room 42 has separate horizontal and vertical exits. Drops into Rooms 39 and 41 have no return tile. Entering Room 27
requires Pinwheel for onward progress. Room 26 E2 uses a 64-unit landing inset.
Room 70 E2 uses a horizontal landing offset of -16.
Resume older shuffled-map saves with the version that generated them.
The Map Tracker follows the active campaign during a local shuffled run.
What next? checks a route to the ending using your current inventory to suggest a
door or pickup. Button prerequisites appear with the pickup objective. Room 80
E2 leads into a separate pocket, and the map routes it independently.

BUNNY MAP RANDOMIZER (EXPERIMENTAL)
----------------------------------
Full Completion requires the ending route to pass through the boss arenas
and the Room 5 portal and Room 48 switch events. All intended usable exits,
86 rooms and 50 Bunny pickups are accessible. Easy favors vanilla boss order
and keeps Chelsea last. Hard shuffles order within the event requirements.

Truly Random shuffles the ending among eligible exits, including spawn.
The generated seed must have a playable route to the ending. Individual
bosses, switches, orb gates, rooms and pickups may be optional or inaccessible.

Both objectives give orb gates reversible side branches. They can contain
rewards, corridors and a second gate of another color. Return through the
same socket to recover each orb. The objectives have no four-color checklist.
Room 77 can be crossed from Exit 1 to Exit 2 with one time power and the purple switch. Entering
Exit 2 on the return trip lets Bunny recover the installed purple orb.
Room 72 opens permanently from Exit 1 with purple. Room 12 Exit 2 requires a visit to Room 24. Room 42's shuffled-map pickup uses
its actual approach and carries no inherited green-orb requirement.

Open Map Tracker from the Randomizer settings during a shuffled run. In discovered rooms, a filled
teal circle marks a doorway you have departed through or arrived at. A hollow amber
square marks an unvisited exit. One-way landings appear when discovered. Select a room for route arrows and the next exit from your
current room. Click again to cycle through reachable exits in order. Click empty space to clear. The guide uses discovered links and
their fixed return doors, live movement items, and known room traversal rules.
Solid arrows show only doorway crossings. Opposing vanilla door markers align
across the increased gaps between rooms. The full map fits the available space when opened. Drag to pan and use the wheel to zoom. Discoveries resume with the seed. Both physical openings in Room
76 lead to one mapped partner. Ordinary room changes, recalls, and the entrance
tester do not count as discoveries. The native map keeps its normal behavior.

Room 9 allows early attempts. Its guaranteed route uses Gears or Wall Jump.
Use the previous launcher to resume previous shuffled-map layouts.
Room 7 needs one time power to cross. Room 37 needs six to collect and leave,
or three if its reward is a time power. Room 76 Easy needs Gears, Wall Jump,
Running Sandals and one time power. Its Hard pickup has no requirement.
The Room 85 pickup is downstream of 41 and the 45 button. Both 52 E1 and E3
count for the 48 E4 switch. The Room 5 portal chain includes 24 and 52 E1.
Moving from 78 E2 to its other exits needs Wall Jump and Running Sandals.
23 E2 uses a fixed landing. 20 E2, 32 E3, and 71 E1 use standard landings.
69 E2 uses X +64, Y +48. Wall Jump allows both crossings in Room 71.
Footing and the Room 71 first-visit text still require live Windows testing.



ENTRANCE TEST (EXPERIMENTAL RESEARCH TOOL)
-----------------------------------------
This is the manual doorway tester, separate from the new local Bunny map option.
Ordinary local/AP launches refresh the EXE without the entrance-test hooks.

1. In Entrance Test, click Launch test game. It uses vanilla item placements and
   its own save, initially copied from Local_Save if available. Load a slot, or
   start a fresh one to test without previously collected movement abilities.
2. Choose Bunny/Chelsea and the target Room / Exit. Rooms use the existing game
   IDs starting at 0; physical exits are numbered from 1 within each room. The
   diagram shows doorway numbers and the selected landing cross. All 382 normal
   exit openings are listed, plus 12 arrival-only points with no return doorway.
3. Click Arm next exit. Cross ANY normal doorway in the selected campaign
   (the starting room's left/right doors are convenient). It takes you to the
   selected entrance, once. It does not automatically create a return connection.
   Menus, save loads and scripted warps do not consume this normal-doorway route.
4. Adjust Offset X/Y BEFORE arming to change the landing. X increases rightward,
   Y downward; 32 coordinate units is one tile. Initial positions are geometric
   estimates, not verified safe spawns. Offsets outside the room are rejected.
   Incoming velocity is cleared, but hazards and boss scripts remain active.
5. Label the entrance and record entry/escape requirements, routes to other
   numbered exits, and hazards/gates. Notes and offsets save automatically;
   Mark room Open marks every entrance in that campaign's room while keeping
   existing route notes and offsets. Different entrances can need different rules.
6. Reload your starting save and repeat with Next. Disarm cancels an unused
   route. Re-arm after changing the target/offsets; edits do not alter an already
   armed route. Progression/grants affect ONLY this test save. Normal game saves
   are still manual; the client does not save your current position automatically.
7. Export catalog + notes creates one JSON containing both campaigns, stable
   entrance keys, coordinates, annotations and fired-route history to send back
   for logic work. Persistent working notes are in Data/Entrance_Test/notes.json.

Drops, shared destination slots, missing return doors and scripted finale/warp
behavior need individual verification. Alternate file175 is not a separate room;
ordinary room79 is cataloged. A successful landing is not proof of a safe route.

ARCHIPELAGO
-----------
APWorld/bunny_must_die.apworld v1.0 is included. Install the
world through Archipelago's Install APWorld button for new generation, replacing
the older Bunny world. Keep only one installed Bunny APWorld and restart Archipelago.
Existing 0.8.0–0.8.3 seeds remain supported and do not need regeneration.

Create YAML exports your player configuration. For solo play, use Anywhere
placement and only your YAML in Archipelago's Players folder. Generate using
Archipelago, then upload the resulting AP_*.zip at archipelago.gg/uploads and
create a room, or open that ZIP with ArchipelagoServer.exe locally.

Connect in this client's Archipelago tab with host:port, exact slot name and
room password. archipelago.gg:PORT uses verified secure WSS automatically.
For a local server, use localhost:38281 unless it uses another port.
Check the displayed seed/settings, then Launch AP Game. Resume with the same
room/seed/slot. Slot passwords stay in memory and are not saved in configuration.

Campaign chooses Bunny, Chelsea or Both checks/rewards/completion. Both characters
stay playable; the unselected campaign retains vanilla pickups. Full accessibility
makes all enabled checks reachable; Minimal guarantees completion and can leave
optional checks unreachable. Boss checks are optional; campaign completion is
still required when they are off. Nothing is one shared reward type with multiple
separately indexed copies and grants no inventory or stats.

WEAPONS
-------
Normal: vanilla drops and pickup switching; no weapon checks/rewards.
Normal with Checks: five named unlocks and five checks. Locked pickups check
without equipping; receiving the unlock allows normal switching on later pickups.
Randomized: native pickups check without equipping. Each new reward switches to
a different weapon from the preceding planned reward. The starting Sylph Shooter
is excluded from the first roll. A-B-A is allowed; A-A is excluded.

Duplicate drops are permitted only in the two weapon-check modes. Each weapon
checks once; later pickups do not repeat the AP popup. Both + boss checks +
Randomized has 30 Random Weapon rewards. Other configurations have fewer.

Existing saved/queued reward plans never change, including old adjacent repeats.
On loading, the latest applied random weapon restores during three healthy Bunny
gameplay ticks. Later gameplay does not continually force equipment.

Enable Cheats reveals Admin weapons (all ten modes) for Randomized. Unused modes
may malfunction or softlock. The previous planned weapon is excluded if it is
in the active pool; changing cheats affects future plans, not saved ones.

MESSAGES / CONNECTION / DEATHLINK
--------------------------------
Checks at the bottom: You got ITEM for PLAYER (GAME).
Receipts at the top: You got ITEM (Bunny/Chelsea) from PLAYER.
Own check/receipt: You got ITEM (Bunny/Chelsea).
Official names stay; numbered-copy suffixes disappear. Nothing gets its own
natural sentence. Original achievements and story text retain their own messages.

Receipts wait for live healthy gameplay in their campaign and for the current
textbox to close. Missing acquired items from an older save restore together;
consumed Dolls/Elixirs do not refill indefinitely. Menus never grant from previews.

Disconnects reconnect automatically. Locally recorded checks persist and resend.
The session card shows current seed settings and pending rewards by campaign. Receipt indexes prevent rerolls/duplicate grants.

DeathLink and Chelsea Elixir revival behavior default to the seed settings and
can be toggled in the client. Bunny Doll revivals count as deaths. Scripted
final-fight deaths do not; genuine combat deaths do. Incoming echoes are suppressed.

IN-GAME MAP / COLLECTION / LEADERBOARDS (TEST BUILD)
--------------------------------------------------
The game's own map now marks missing item locations and removes their icons
when collected. Open it normally; no artwork extraction or client-map loading
is needed for this feature. The full room layout is visible by default: unexplored
areas use 40% brightness, explored areas keep their native brightness. This is a
display change; room-entry triggers and real exploration/save flags stay intact.
Missing item icons are white; an existing AP hint turns the corresponding icon
red. Hints update while the map is open and restore on reconnect/relaunch. Item
icons stay bright even in unexplored rooms; collecting one removes it normally.
The native map covers the 50 original item locations in each campaign. Boss and
weapon checks remain functional, but have no map markers. The external Location
Map tab has been removed; no map toggle or YAML option is needed.

AP: missing-map icons reconcile saved checks and server-confirmed completed
locations on every connection, including after client updates or incomplete
local collection history. Offline pickups stay completed until acknowledged;
received rewards never count as location checks. Live server updates refresh
the map while paused, through the monitor. AP Console logs the restored total.
The displayed item percentage separately follows physical pickups, independently
of received items or server auto-release. The journal persists collection
history per seed/team/slot. Boss/weapon checks do not count toward this percentage.
The excluded campaign in a single-campaign AP slot keeps its vanilla map/count.
All launcher modes block Steam achievement unlocks and achievement-progress writes
for both campaigns. The launcher verifies the protection before starting the game.

Local: native map coordinates follow the local seed's item permutation, so an
icon points to the shuffled item's pickup location. Native inventory/grants,
and item percentage retain their normal behavior.

Steam leaderboard time submissions (regular and all-items boards) are disabled
in Boss Rush, local randomizer, Entrance Test, and Archipelago. Each launch
checks both protections before opening the game. The local timer and results screen
remain visible. Existing leaderboard entries are not deleted. Your original
unmodified game executable is unaffected.

Existing AP journals import their earlier saved item checks as a one-time
collection baseline. Earlier released checks cannot be distinguished from actual
pickups; the client logs this limitation. Future releases never add to physical
collection history. A fresh AP seed gives the clearest test of the new counter.

This build passed native x86 emulation and client regression tests. Native
Windows map rendering, ending screens and live leaderboard behavior still need
your gameplay test. Keep Data when updating and continue to save in-game.

NATIVE MAP HINTS
----------------
Hints are cached in the session journal and fetched again from Archipelago on
reconnect. The client subscribes to future hint changes, including hints created
through another game when their physical location is in your world. It never
automatically buys or creates hints. A hint for an item located in another game
has no native map marker here. Boss/weapon hints remain readable in AP Console.
The previously discussed popup text-color change is still pending.

HELP / AP CONSOLE / TROUBLESHOOTING
----------------------------------
Help opens this README, the bundled AP setup guide, the log folder, diagnostics
export, and About. About lists client/bundled-world versions and tested AP version.
The guide is also available as APWorld/SETUP.txt. It explains first-time setup,
YAML options, generation, website/local hosting, connecting, updates and recovery.

Room chat and !help, !missing, !checked, !hint, !release and !collect go to the
server. Release/collect availability depends on server settings; the client
cannot override the host's policy. /help, /connect, /disconnect and /status are
local commands. Host /release PLAYER belongs in the host administration console.

Completion-triggered collect/release follows the server's settings for your
slot; it does not require the entire team to finish. A Both slot reports its
completion after both campaigns are finished.

Export Diagnostics creates a ZIP with version, settings, logs and the current
session state/backups, including the session refused for unreadable state. It excludes game assets, native saves and the in-memory
slot password. Review before sharing: player/seed names and chat are included.
Disk logs rotate at 5 MiB with two archives; the console's visible history is bounded.

Failed check saves retry without discarding the pickup event. Saved boss defeats
recover pending checks. Session/config writes are atomic with validated backups;
corrupt session copies refuse a silent reset. Recovery from a backup is logged in the AP Console with next steps. Errors
explain how to preserve progress and export diagnostics.

Sustained processing errors (five seconds), pickup-buffer overflow, or safeguard
failure close only this launcher's game and explain recovery. The independent
Windows guardian also detects launcher crashes or stalled heartbeats (about
20 seconds). It never forces a save. Restart and load your last in-game save.
A healthy network disconnect alone keeps the game running with checks recorded.

Automated validation details are in App/Docs/VALIDATION.txt. Actual Windows
startup/gameplay still requires live testing; the bundled Windows runtime could
not execute here because the build environment disallows Wine's Unix sockets.
The EXE/package, runtime imports, native code, protocol and UI paths were audited;
Linux real-Tk tests check layout. A full playtest with another game's client
remains outstanding. Native map appearance and hint persistence were confirmed
in the player's 1.3.1 Windows test; further gameplay testing remains useful.
