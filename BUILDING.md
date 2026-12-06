# Source and build guide

## Inspect the release

| Path | Contents |
| --- | --- |
| [App](App) | Launcher, local generator, traversal rules, Map Tracker, Boss Rush, Archipelago client and native patch payloads |
| [App/Build](App/Build) | C and assembly sources, payload builders, Windows bootstrap and packaging script |
| [APWorld/bunny_must_die](APWorld/bunny_must_die) | Editable Python and metadata from the released APWorld |
| [App/tests](App/tests) | Regression tests |
| [Release files](release-sha256.txt) | SHA-256 checksums of the original Windows ZIP, launcher and packaged APWorld |

The [v1.0 source snapshot](https://github.com/OnBreakFYI/Bunny-Must-Randomize/tree/6a56bb4737491ff38e6e8529eea073e6237de3cd) contains the launcher and APWorld sources corresponding to the published Windows ZIP. The root LICENSE covers the project’s original code. New packages include a copy of that license with the launcher and inside the APWorld.

The v1.0 release uses Python with Tk, websockets 13.1 and certifi 2026.7.22. The Windows ZIP includes the private Python runtime and its dependency notices. The original game executable comes from the player's installation. Room template files used by this release are listed by checksum in [App/assets/map-sha256.txt](App/assets/map-sha256.txt).

## Work from source

Run these commands from the repository root using Python 3. The first command extracts and verifies the rooms from your installed Steam game into a private cache. The second builds the installable APWorld directly from its browsable source.

```text
python tools/release_inputs.py maps "path/to/Steam/steamapps/common/Bunny Must Die"
python tools/release_inputs.py apworld
cd App
python -m unittest discover -s tests
```

For Windows packaging, provide the matching private Python runtime and launcher executable to [package_windows.py](App/Build/package_windows.py). The originals are in the v1.0 download. The launcher source is [launcher.c](App/Build/launcher.c). The prebuilt native payloads are included in App, with their C/assembly sources and regeneration scripts in App/Build.
