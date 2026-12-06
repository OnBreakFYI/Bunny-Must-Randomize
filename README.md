# Bunny Must Randomize

A Windows randomizer for *Bunny Must Die! Chelsea and the 7 Devils*. Play Bunny or Chelsea with shuffled items, entrances and weapons, race through Boss Rush, or join an Archipelago multiworld.

[Project site and Windows download](https://bunny.onbreak.fyi/) · [Player guide](README.txt) · [Archipelago setup](APWorld/SETUP.txt)

## Play

Extract the complete Windows ZIP, launch **Bunny Must Randomize v1.0.exe**, and select your installed copy of the supported Steam release. The launcher checks the game executable, builds a separate runtime copy, and patches that copy. During play it reads and writes the running copy's memory for entrance routing, item delivery, boss tracking and related features. Archipelago mode also connects to the multiworld server you select.

- **Local Randomizer** offers independent item, map and weapon settings. Full Completion builds around progression and bosses. Truly Random allows a shorter route to the ending. Map Tracker shows discovered doors and can suggest what to do next.
- **Boss Rush** sends you from a reward room to native boss arenas. Pick two rewards on Easy or one on Hard. A hitless boss earns another pick.
- **Archipelago** supports Bunny, Chelsea or both with item checks on the original map. Use Create YAML for your slot settings and install the bundled APWorld to generate a multiworld.

## Inspect the release

| Path | Contents |
| --- | --- |
| [App](App) | Launcher, local generator, traversal rules, Map Tracker, Boss Rush, Archipelago client and native patch payloads |
| [App/Build](App/Build) | C and assembly sources, payload builders, Windows bootstrap and packaging script |
| [APWorld/bunny_must_die](APWorld/bunny_must_die) | Editable Python and metadata from the released APWorld |
| [App/tests](App/tests) | Regression tests |
| [Release files](release-sha256.txt) | SHA-256 checksums of the original Windows ZIP, launcher and packaged APWorld |

The v1.0 release uses Python with Tk, websockets 13.1 and certifi 2026.7.22. The Windows ZIP includes the private Python runtime and its dependency notices. The original game executable comes from the player's installation. Room template files used by this release are listed by checksum in [tools/map-sha256.txt](tools/map-sha256.txt).

## Work from source

Run these commands from the repository root using Python 3. The first command copies and verifies the release's room templates from a downloaded v1.0 ZIP into your checkout. The second builds the installable APWorld directly from its browsable source.

```text
python tools/release_inputs.py maps path/to/Bunny_Must_Randomize_v1.0.zip
python tools/release_inputs.py apworld
cd App
python -m unittest discover -s tests
```

For Windows packaging, provide the matching private Python runtime and launcher executable to [package_windows.py](App/Build/package_windows.py). The originals are in the v1.0 download. The launcher source is [launcher.c](App/Build/launcher.c). The prebuilt native payloads are included in App, with their C/assembly sources and regeneration scripts in App/Build.

## Development and support

Simon designed the randomizer, documented the room, exit and pickup requirements, and spent hundreds of hours playtesting it. ChatGPT/Codex was used extensively for implementation and debugging. Simon maintains the project.

For help or to report a bug, post in the Archipelago support channel or join the [Bunny Must Randomize project Discord](https://discord.gg/qRbbNwkABf). For bug reports, include the release version, seed, campaign, options and the room or entrance where the behavior occurred.

The [MIT license](LICENSE) covers the project's original code. The game and game-derived assets belong to their respective owners. Python, Tcl/Tk, websockets, certifi and Archipelago retain their own licenses. [Python](https://www.python.org/) · [Tcl/Tk](https://www.tcl-lang.org/) · [websockets](https://github.com/python-websockets/websockets) · [certifi](https://github.com/certifi/python-certifi) · [Archipelago](https://github.com/ArchipelagoMW/Archipelago)
