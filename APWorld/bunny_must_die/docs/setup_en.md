# Bunny Must Die! Archipelago setup

For APWorld v1.0 and Bunny Must Randomize v1.0 on 64-bit Windows 10/11.
Generation and connections are tested with Archipelago 0.6.7. You need your
own installed copy of the supported old Steam release of Bunny Must Die!
The launcher validates its executable; other releases are not interchangeable.

On first use, the launcher reads the rooms from your Steam installation. On Windows, the private game copy, room cache, generated maps and saves live under %LOCALAPPDATA%/Bunny Must Randomize, in a directory specific to this launcher location. When updating in place, the launcher copies an existing Data folder there on first start and preserves the original as a backup.

## Install the client and APWorld

1. Extract the entire client ZIP into a writable folder. Keep `App` beside
   `Bunny Must Randomize v1.0.exe`. The private Python runtime is included.
2. Open `Bunny Must Randomize v1.0.exe`, browse to your original game folder, and select
   **Validate Folder**. The launcher creates its own runtime copy.
3. Open Archipelago's launcher, choose **Install APWorld**, and select
   `APWorld/bunny_must_die.apworld`. Keep one installed Bunny world, with that
   exact filename, and restart Archipelago after replacing an older version.

The client has four tabs: Randomizer, Boss Rush, Create YAML, and Archipelago.
Randomizer is standalone local play; the Archipelago tab connects to real servers.

## Create settings and generate a seed

1. In **Create YAML**, enter a unique slot name (1–16 characters), select your
   settings, and export. Keep the name: you will use it when connecting.
2. Put the exported YAML in Archipelago's `Players` folder. For solo play,
   use **Anywhere** placement and only your YAML. For multiplayer, the person
   generating gathers each player's YAML and any required custom APWorlds.
3. Run **Generate** in Archipelago. The resulting `AP_*.zip` is in its `output`
   folder. Generate this custom world locally; the public website cannot
   generate from an APWorld installed only on your computer.

### Settings

| Setting | What it does |
| --- | --- |
| Campaign | Complete Bunny Must Die, Chelsea and the Seven Devils, or both. Both characters remain playable. The other campaign keeps vanilla pickups. |
| Easy (default) | Required sections use expected movement abilities or safer alternatives. |
| Hard | Some sections require difficult movement without the usual abilities. |
| Normal weapons (default) | Vanilla pickup switching; no weapon checks or AP weapon rewards. |
| Normal with Checks | Five weapon checks and five named unlocks. Receive an unlock, then pick up that weapon in-game to switch. |
| Randomized weapons | Five weapon checks. Each Random Weapon reward switches to a different weapon from the preceding planned reward. |
| Boss checks | Boss defeats send additional checks. Turning them off still requires campaign completion. |
| DeathLink | Share deaths with other DeathLink players. |
| Elixir DeathLink | Chelsea Elixir revivals trigger DeathLink. |
| Full accessibility | Every enabled check must eventually be reachable. |
| Minimal accessibility | Completion is guaranteed; optional checks may remain unreachable. |
| Other players only | Your items appear in other players' worlds. Use with multiple players. |

Chelsea-only campaigns use Normal weapons. Duplicate weapon drops are enabled
only in the two weapon-check modes; each type checks once. All five weapon
checks require no items in logic.

Random weapon rolls are random from the first reward. The starting Sylph Shooter
is excluded from that first roll. A–B–A is allowed; A–A is excluded. Saved plans
remain fixed through reconnects and reloads. Old queued plans retain their original
results. Admin weapons are a client-side cheat for future rolls and may malfunction
or softlock; they do not change the world's pool.

With Both campaigns and boss checks enabled, Normal has 125 checks and 25 Nothing
copies; Normal with Checks has 130 checks, five named weapons, and 25 Nothing
copies; Randomized has 130 checks and 30 copies of the shared Random Weapon item.
These counts include the 100 normal pickups. Other configurations have fewer
checks. Nothing grants no stats or inventory. Rooms themselves are not checks.

## Host and connect

For website hosting, upload the generated `AP_*.zip` at
[Host Game](https://archipelago.gg/uploads), then create a room. You do not
need a local server while playing there.

For local hosting, open the generated ZIP or its `.archipelago` file with
`ArchipelagoServer.exe`. Its default address on the same PC is `localhost:38281`.
Remote players need the host's reachable address and port.

1. In this client's **Archipelago** tab, enter the host and port, your exact
   YAML slot name, and the room password if one was set.
2. Select **Connect**, check the displayed seed/settings, then **Launch AP Game**.
   A website address such as `archipelago.gg:PORT` uses verified secure WSS
   automatically. Do not use insecure certificate workarounds.
3. Save in-game normally. Close the game before closing the launcher. Reconnect
   to the same room/seed/slot to resume; changing rooms can mean a different seed.

The AP Console accepts room chat and `!help`, `!missing`, `!checked`, `!hint`,
`!release`, and `!collect`. Server policy controls release/collect and automatic
completion behavior. `/help` lists this client's local commands. Host commands
such as `/release PLAYER` belong in the host administration console.

## Update and keep progress

Close the game and all old launcher windows; back up the installation. Replace
EXE, `App`, `APWorld`, and README with the new download while keeping `Data`.
Updates from the old flat layout automatically move saves/settings into `Data`
and archive old scripts under `Data/Legacy_Install`. Conflicting old/new progress
copies stop migration instead of merging them.

APWorld 0.8.0–0.8.3 seeds retain the same IDs, requirements, and client data format.
Existing seeds need no regeneration. Install v1.0 for future generation;
changing an installed world cannot alter an existing seed. Earlier seeds need
matching clients or regeneration. Keep native saves and session journals together.

## Troubleshooting

- **Missing runtime/assets:** extract the full ZIP again, with `App` beside the
  EXE; preserve `Data`. Do not launch from inside the ZIP.
- **Launcher already running:** close the other window. If it has no visible
  window, use Task Manager to stop its leftover process; deleting its lock file
  is not a fix.
- **Wrong seed format or item IDs:** use the client supplied with that seed's
  APWorld, or generate a new seed with the bundled world. Preserve existing saves.
- **Recovered backup:** saved checks and reward plans are retained. If recovery
  repeats, export diagnostics before moving or deleting session files.
- **Neither session copy recovers:** keep `ap_state.json`, its `.bak`, and the
  native save. Export diagnostics; do not silently reset the receipt history.
- **Disconnected:** healthy offline gameplay records checks and resends after
  reconnecting. A launcher crash/stall closes its held game after the guardian's
  timeout. Restart and load your last in-game save; it does not force a save.

**Help** opens this guide, the README, the log folder, diagnostics export, and
version information. Logs live in `Data/Logs`. Diagnostic exports contain
settings, logs, and session records; they omit game files, native saves, and the
in-memory password. They can include names and chat, so review before sharing.

General references: [Archipelago setup](https://archipelago.gg/tutorial/Archipelago/setup_en)
and [server commands](https://archipelago.gg/tutorial/Archipelago/commands_en).
