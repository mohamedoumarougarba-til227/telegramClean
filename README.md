<p align="center"><img src="assets/logo.svg" width="96" alt="telegramClean logo"></p>

# telegramClean

**A free, open-source desktop utility for reviewing, organizing and bulk-cleaning your own Telegram conversations.** Built by Tout Informatique Lazaret (TIL), Niger.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> **[Download telegramClean 2.0.0-rc.1](https://github.com/mohamedoumarougarba-til227/telegramClean/releases/tag/v2.0.0-rc.1)** — free, open source and MIT-licensed. The [Windows CI](https://github.com/mohamedoumarougarba-til227/telegramClean/actions/runs/46112582910) passed 13 offline tests and built a portable x64 candidate. Live Telegram validation of 2.0 is still pending.

![Illustrated layout with fictional data; not a live screenshot](assets/preview.svg)

RC2 is under validation: the new Windows build is a single executable, without adjacent runtime files. The published RC1 source remains available until the RC2 distribution and corresponding-source gates are complete.

## Features

- Native Qt interface; English by default, French, light/dark themes.
- Independent login, scan/refresh, disconnect and revoke-session actions.
- QR login, code login, two-step verification and optional Windows Credential Manager storage.
- Inventory including archives, category filters, search and persistent checkboxes; Ctrl/Shift highlighting.
- Persistent ID-based exclusions with bulk selection and exact-name lookup.
- Suggested cleanup of bots, broadcast channels, old groups, deleted accounts, confirmed inactive accounts and signup-only dialogs.
- Unknown last-seen statuses are not treated as confirmed inactivity.
- Preview/export, typed deletion confirmation, archive alternative, pause/resume, safe stop, and live deselection of pending items.
- Local JSON review state and queue history, CSV reports, retry after fresh scan, configurable completion and per-error tray alerts.
- Respects Telegram FloodWait instead of attempting to bypass it.

## Get started

1. Extract the source archive and run `Lancer.bat` on Windows with Python 3.10+ (3.12 recommended).
2. Obtain your own API ID/hash from [my.telegram.org](https://my.telegram.org/).
3. Connect via QR (Telegram mobile → Settings → Devices → Link Desktop Device) or code.
4. Scan, review the checkboxes and exclusions, then archive or clean.

RC1 is a source release. The RC2 standalone EXE will be attached directly to GitHub Releases only after the Windows and redistribution gates pass. No Python, BAT, installer or adjacent runtime is required for that executable. The executable is not Authenticode-signed. See [distribution and rebuild instructions](docs/RC2-DISTRIBUTION.md).

Developers: `python -m pip install -r requirements.txt`, `python desktop.py`, `python -m unittest discover -s tests -v`.

The original Tk-based 1.2 implementation remains in `cleaner.py`; the new entry point is `desktop.py`. Close the previous version before opening the new one.

## Safety and privacy

Deletion or leaving a group/channel can be irreversible. This utility acts on your own authenticated account and does not delete groups for all members. Bots are blocked before deletion. Archiving does not block bots or leave groups. Owned dialogs, saved messages and system accounts are protected; pinned suggestions are not automatically checked.

Local session, JSON review state and reports are under `%LOCALAPPDATA%/TIL-TelegramCleaner`. Credentials are not written to JSON; optional credential persistence uses Windows Credential Manager. Never share session files, reports, QR tokens, API keys or authentication codes.

Cached inventory is read-only until login and a fresh scan. Jobs are never automatically resumed after restarting. Ambiguous operations are marked uncertain and require review. Pause/stop take effect after the current request; pending tasks can be deselected. Notifications depend on OS settings.

Independent of Telegram; not endorsed by Telegram. Follow its [API terms](https://core.telegram.org/api/terms). See [SECURITY.md](SECURITY.md), [third-party notices](THIRD_PARTY_NOTICES.md) and [releases](https://github.com/mohamedoumarougarba-til227/telegramClean/releases).

## License

MIT for TIL's original code; dependencies retain their own licenses. Free to use, modify and share.

## Français

Utilitaire gratuit et open source de nettoyage Telegram. Sélectionnez Français dans l'en-tête. Consultez `LISEZ-MOI.txt` avant toute suppression.
