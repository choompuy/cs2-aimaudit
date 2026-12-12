# Migration phase 1 — Settings and local library management (0109)

The React client can now manage the local demo library and core account settings.

- Settings API reads the current SteamID64, CS2 replays folder, storage report and legacy analysis defaults.
- SteamID64 and replay-folder settings can be saved to the existing `accounts.json`, preserving other account fields such as saved share codes.
- Demo files can be imported from the browser using a streamed raw-body upload. The server enforces a 2 GiB limit, validates supported demo extensions and passes the stream to `store.add_demo`; no client filesystem path is accepted.
- Library entries can be removed. The underlying store semantics are preserved: copied demo files are deleted, linked files are only unlinked from the library.
- Parsed/unpacked cache and icon cleanup are explicit actions. Cache and viewmodel snapshots are invalidated afterward.
- The Settings page reports storage use, local data directory, account values, offline state and the current legacy analysis defaults.

The analysis threshold values are displayed but not editable in the React client yet; the current Streamlit session defaults are not silently replaced with a new persistence format. Steam share-code import, remote demo download, replays-folder scan and background progress jobs are the next library workflow slice.
