# Third-party licenses

Everything this repository ships is either original code (MIT, see LICENSE)
or covered below. Artwork that the tools download onto the user's machine
(Valve's radar images and weapon / status icons) is never committed here;
its provenance is documented in docs/ASSETS.md instead.

## Tools referenced but not distributed

Map icons and loading screens are downloaded from
https://github.com/MurkyYT/cs2-map-icons into the local data folder.
The artwork belongs to Valve Corporation and is not included in this repository.

These are invoked by name on the user's machine and never shipped:

  * Source2Viewer-CLI (https://github.com/ValveResourceFormat/Source2Viewer-CLI)
    — the optional `game` source of tools/fetch_icons.py decompiles icons
    straight out of a locally installed CS2. Its binary is only executed
    when present on PATH (or at $AIMAUDIT_S2V); nothing of it is copied
    into this repository.
