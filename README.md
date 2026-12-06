# Bunny Must Randomize

Play *Bunny Must Die! Chelsea and the 7 Devils* with shuffled items and entrances, take on Boss Rush, or join an Archipelago multiworld as Bunny, Chelsea, or both.

## Start here

Download the [Windows release](https://bunny.onbreak.fyi/), extract the entire ZIP, and open **Bunny Must Randomize v1.0.exe**. Select your installed copy of the supported Steam release and click **Validate Folder**. Requires 64-bit Windows 10 or 11.

On first use, the launcher reads the rooms from your Steam installation. On Windows, the private game copy, room cache, generated maps and saves live under %LOCALAPPDATA%/Bunny Must Randomize, in a directory specific to this launcher location. When updating in place, the launcher copies an existing Data folder there on first start and preserves the original as a backup.

**Which edition do I need?** This integration supports Platine Dispositif’s Windows game as published by Rockin’ Android on Steam (app 250660). It went on sale in September 2013 and was retired from the Steam store on July 31, 2019. Existing Steam owners can reinstall it from their library. The launcher checks the executable for this edition. [Publisher’s release and retirement announcements](https://store.steampowered.com/oldnews/?appids=250660&feed=steam_community_announcements)

The launcher makes a separate copy of the game. During play it reads and writes that copy’s memory to route entrances, track bosses, and deliver items.

## Local Randomizer

On **Randomizer**, choose a seed, item, map and weapon settings, and a difficulty. Click **Launch Local Randomizer**. For shuffled maps, **Full Completion** builds around boss and item progression. **Truly Random** can put the ending just a few rooms from spawn. Open **Map Tracker** to see doors you’ve used, click a room to find a route back, or use **What’s Next?** for a progression hint.

## Boss Rush

Open the **Boss Rush** tab, choose a seed and difficulty, and click **Start / Resume**. Pick Bunny or Chelsea in-game. Choose rewards in the starting room, then walk through the right door to fight. Defeat the boss to refresh the rewards. A hitless victory earns one extra pick next round.

- **Easy** gives two picks per round and a save point in the starting room. Bunny starts with Gears to the Past and Chelsea starts with Ladder.
- **Hard** gives one pick per round and removes the starting-room save point.

You can shuffle the boss order on either difficulty. During a run, **Queue New Game** applies the selected settings the next time you cross a doorway or select a save file from the game menu.

## Archipelago

Use **Create YAML** to choose a slot name and export your settings. Install the bundled APWorld to generate a multiworld, then use the **Archipelago** tab to connect with your server address and slot name. Archipelago uses the original map. [Setup guide](APWorld/SETUP.txt)

## Debugging

With the **launcher** focused, type `debug` anywhere to reveal two hidden tabs. No Enter key is needed.

- **Debug / Grants** lets you grant items, equip Bunny weapons, test an incoming DeathLink, and inspect session and boss state.
- **Entrance Test** lets you try doorway pairs, adjust landing offsets, and record traversal notes.

The **Archipelago** tab has a separate **Enable Cheats** checkbox for its admin weapon options.

## Development and support

Simon designed the randomizer, documented the room, exit and pickup requirements, and spent hundreds of hours playtesting it. ChatGPT/Codex was used extensively for implementation and debugging. Simon maintains the project.

For help or to report a bug, post in the Archipelago support channel or join the [Bunny Must Randomize project Discord](https://discord.gg/qRbbNwkABf). For bug reports, include the release version, seed, campaign, options and the room or entrance where the behavior occurred.

[Browse the source and build instructions](BUILDING.md). The [MIT license](LICENSE) covers the project's original code. The game and game-derived assets belong to their respective owners. The launcher reads the room files from your installed Steam copy when you validate the folder or start a game. The standalone APWorld contains Python, metadata and documentation. Python, Tcl/Tk, websockets, certifi and Archipelago retain their own licenses. [Python](https://www.python.org/) · [Tcl/Tk](https://www.tcl-lang.org/) · [websockets](https://github.com/python-websockets/websockets) · [certifi](https://github.com/certifi/python-certifi) · [Archipelago](https://github.com/ArchipelagoMW/Archipelago)
