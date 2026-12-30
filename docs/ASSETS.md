# Assets: sources and local synchronization

Run `python tools/sync_assets.py` to refresh map icons, screenshots, calibrated
radars and rank artwork. `python tools/sync_assets.py --if-missing` skips complete
local sets and is used by `start.bat`. The individual fetchers remain available
for targeted updates and retain their existing environment opt-outs.

Map resources are pinned in `tools/map_asset_source.py`; rank artwork is pinned
to a commit and checked against SHA-256 hashes in `tools/fetch_ranks.py`.
To update maps, change `COMMIT` and rerun the sync without `--if-missing`.
Rank updates also require updating the hashes. Map images and their calibration
are downloaded from the same commit. Downloads remain in `data/` and are not
committed. Source artwork belongs to Valve. See the attribution below.

CS2-AimAudit draws on several kinds of third-party art. None of the Valve
artwork is committed here - it lives on the user's machine in the data
folder, downloaded by a script that pins exactly what it takes. The repo
ships only the code: the fetchers, the loaders and the tests.

| Art | Used by | Written by | Provenance |
| --- | --- | --- | --- |
| Radar images | the Map page, the 2D replay | `tools/fetch_radars.py` | Valve's radar art and calibration published by [cs2-map-icons](https://github.com/MurkyYT/cs2-map-icons) |
| Map icons and loading screens | map cards, match headers and map columns | `tools/fetch_map_artwork.py` | Valve's game artwork published by [cs2-map-icons](https://github.com/MurkyYT/cs2-map-icons) |
| Weapon / status icons | tables, the 2D replay, the kill feed | `tools/fetch_icons.py` | Valve's HUD art (the Panorama icons, flat silhouettes in the kill-feed style), mirrored in the open [counter-strike-icons](https://github.com/Juknum/counter-strike-icons) project; or decompiled by the user from their own CS2 install |
| Competitive rank icons | match scoreboard | `tools/fetch_ranks.py` | Valve's CS2 skill group artwork from [counter-strike-icons](https://github.com/Juknum/counter-strike-icons) |
| The two eye icons | the 2D replay player list | committed in `web/src/replay/roundrep.js` | [Lucide](https://lucide.dev) `eye` / `eye-off`, ISC License (see THIRD_PARTY_LICENSES.md) |

Counter-Strike, Counter-Strike 2 and all related artwork are trademarks
and/or copyrighted works of Valve Corporation. The counter-strike-icons
mirror republishes the Panorama images; this repository
claims no rights to it and only points a downloader at it, exactly like
the radar flow does.

## The flow, one rule for both fetchers

`start.bat` runs the fetchers with `--if-missing` on every start:

* everything is already there -> does nothing, instantly;
* the matching `AIMAUDIT_NO_RADARS` / `AIMAUDIT_NO_ICONS` /
  `AIMAUDIT_NO_MAP_ARTWORK` is set -> the
  download is opted out for good;
* no internet / the host is blocked -> a note, exit code 0, and a
  `.fetch_failed` marker (in the same folder) makes the next automatic
  attempt wait a day. The launcher never blocks on this.

The match scoreboard requests public Steam avatars when displayed. Steam IDs
are sent to Steam to retrieve the images. Offline or unavailable profiles use
initials instead. Artwork downloaders run separately. A missing, empty or broken
asset folder is a normal state: the Map page falls back to a plain grid
in game units, and every weapon / status slot falls back to the localized
text name, exactly what the app showed before the icons existed.

## Map artwork

`tools/fetch_map_artwork.py` downloads map icons and loading screens from
cs2-map-icons into `data/map-artwork`, converting them to WebP locally.
The launcher skips the download when the manifest and files are present.
Run the script without `--if-missing` to refresh the assets. Set
`AIMAUDIT_MAP_ARTWORK_DIR` to use a different folder. CS2 is not required.

## Radar images

See the README section "Radar images for the Map page". In short:
`python tools\fetch_radars.py` (or the launcher) downloads the PNGs and
calibration from cs2-map-icons into `data\radars` and writes
`map_data.json`. A source marker triggers a one-time migration from the
previous radar source. `AIMAUDIT_RADAR_DIR` points somewhere else.

## Weapon / status icons

```
data\icons\<key>.svg        one silhouette per icon
data\icons\manifest.json    {"<key>": {"file", "w", "h", "sha256", "source"}}
```

The icons are the flat silhouettes the CS2 kill feed itself shows.
Two families, one folder, all mirrored under
`cs2/panorama/images/` in counter-strike-icons:

* **weapons** - `icons/equipment/<name>.svg`; the file names equal the
  demo weapon names (`ak47`, `awp`, `knife_karambit`, ...), the app
  additionally maps a few aliases (`usp` -> `usp_silencer`,
  `p2000` -> `hkp2000`, ...) in `ui/icons.py`.
* **status icons** - `hud/deathnotice/*.svg` (the kill-feed modifiers:
  `penetrate` -> `wallbang`, `blind_kill` -> `flashed_kill`, ...),
  `hud/teamcounter/*.svg` (the armor / helmet badges) and
  `icons/ui` / `icons/equipment` for the rest (`hourglass`, `defuser`,
  `kill`, ...); `ICON_PATH` / `IMAGE_FILE` in
  `tools/icon_sources.py` hold the mapping. The `c4` key is a weapon
  icon (`equipment/c4.svg`) that also marks the bomb carrier; the
  planted bomb (`bomb`) reuses it tinted red, the explosion
  (`bomb_explode`) shows `equipment/planted_c4.svg`.

### Security: sanitize, pin, verify

Every file, from either source, passes `sanitize_svg()` (in
`ui/icons.py`, used by both the fetcher and the loader) before anything
else: `<script>` blocks, `on*` event attributes, `<foreignObject>`,
external `href` / `xlink:href` / `<use>` (local `#fragment` references
survive) and DOCTYPEs are stripped, and a missing `xmlns` / `viewBox` is
added. The sanitizer is idempotent - a clean file passes through
byte-for-byte.

The **SHA-256 pins in `tools/icon_sources.py` are hashes of the sanitized
content**, not of the raw download, so re-sanitizing a fetched file never
changes it: what was downloaded is exactly what the loader later
verifies.

The mirror flow re-checks every file: a download whose sanitized content
does not hash to its pin is **skipped, not saved**. The loader
(`ui.icons`) verifies the hash again on every load - a file that fails
(any tampering, any corruption) is simply "no icon": the UI shows text,
never a broken image, and never raises.

Icons are never inlined as raw SVG anywhere. They enter the DOM as base64
`data:image/svg+xml` URIs behind `mask-image` (CSS) or get drawn through
an alpha-mask `source-in` composite (canvas) - the silhouette is a mask,
the colour always comes from the surrounding UI (part of the art carries
no `fill="white"` and would render black otherwise).

### The `game` source

`--source game` decompiles the icons straight out of the user's own CS2
installation instead of the mirror - useful for weapons newer than the
pinned mirror commit:

1. find the game folder: `--cs2-dir` / `AIMAUDIT_CS2_DIR`, else every
   default Steam root's `steamapps/libraryfolders.vdf` is parsed for
   library folders and `steamapps/common/Counter-Strike Global
   Offensive` is checked;
2. [Source2Viewer-CLI](https://github.com/ValveResourceFormat/Source2Viewer-CLI)
   must be on `PATH` or at `AIMAUDIT_S2V`;
3. the `.vsvg_c` paths inside `pak01_dir.vpk` are **discovered** through
   `--vpk_list --vpk_extensions vsvg_c`, never assumed - the file names
   inside the VPK are not guaranteed to match the mirror's;
4. each icon is decompiled with `--vpk_filepath <path> --vpk_decompile
   --output <dir>` (output files, not stdout - the CLI's stdout mixes
   resource types), sanitized, and written with `"source": "game"` in
   the manifest.

`--source auto` (what the launcher effectively gets from
`--if-missing`) uses the mirror; `game` is an explicit opt-in. The
decompile working directory `.tmp_s2v` is created inside the icons
folder and removed afterwards - the app never writes to the system temp.

**Caveat, stated plainly:** this flow follows the Source2Viewer-CLI
documentation and was tested against the mirror set, but it could not be
verified against a real, current CS2 installation while writing this
feature. If a path cannot be found the key is skipped silently and the
mirror / the text fallback still apply.

### Environment variables

| Variable | Meaning |
| --- | --- |
| `AIMAUDIT_NO_ICONS` | `1` skips the download for good (the text fallback everywhere) |
| `AIMAUDIT_ICON_DIR` | read the icons from another folder (tests use this) |
| `AIMAUDIT_CS2_DIR` | the CS2 install folder for `--source game` |
| `AIMAUDIT_S2V` | the path of the Source2Viewer-CLI binary |
| `AIMAUDIT_NO_RADARS` | the same opt-out for the radar images |
| `AIMAUDIT_RADAR_DIR` | the radars from another folder |

The "Delete the icons" button in the app's library settings clears the
folder (and the in-memory cache) the same way the radars can be cleared;
the next `start.bat` re-downloads both.
