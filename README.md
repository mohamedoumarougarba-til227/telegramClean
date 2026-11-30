<p align="center"><img src="assets/logo.svg" width="96" alt="telegramClean logo"></p>

# telegramClean

**A free, open-source desktop utility for reviewing, organizing and bulk-cleaning your own Telegram conversations.** Built by Tout Informatique Lazaret (TIL), Niger.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> **[Download telegramClean 2.0.0-rc.2 — Standalone Windows x64 (`telegramClean-Windows-x64.exe`)](https://github.com/mohamedoumarougarba-til227/telegramClean/releases/download/v2.0.0-rc.2/telegramClean-Windows-x64.exe)**  
> **[Release v2.0.0-rc.2 (checksums, sources, legal notices)](https://github.com/mohamedoumarougarba-til227/telegramClean/releases/tag/v2.0.0-rc.2)**  
> **Release candidate (pre-release):** automated Windows regression tests, standalone EXE verification, and LGPLv3 library recombination checks pass in CI. Interactive live Telegram testing on an actual user account remains the owner's explicit responsibility before declaring a stable release.

---

## Interface previews (demo mode — fictional data)

The screenshots below were captured natively from the Qt desktop build in demo mode using strictly fictional entries (`Demo bot @demo`, `Example group`, `Protected`). They do not depict any real Telegram account.

| Light mode (English) | Dark mode (English) |
| --- | --- |
| ![telegramClean 2.0.0-rc.2 light mode](assets/screenshots/demo-light.png) | ![telegramClean 2.0.0-rc.2 dark mode](assets/screenshots/demo-dark.png) |

<details>
<summary>More previews: French UI, search filter, persistent exclusions, active batch & local history</summary>

| Interface en français (mode sombre) | Search & live filtering |
| --- | --- |
| ![telegramClean French dark mode](assets/screenshots/demo-fr.png) | ![telegramClean search filter](assets/screenshots/demo-search.png) |

| Persistent exclusions dialog | Active batch progress |
| --- | --- |
| ![telegramClean exclusions dialog](assets/screenshots/demo-exclusions.png) | ![telegramClean active job](assets/screenshots/demo-job.png) |

| Local operation history |
| --- |
| ![telegramClean local history](assets/screenshots/demo-history.png) |

</details>

---

## Downloads & verification (Windows x64)

1. Download **`telegramClean-Windows-x64.exe`** directly from the [v2.0.0-rc.2 release](https://github.com/mohamedoumarougarba-til227/telegramClean/releases/tag/v2.0.0-rc.2).
2. **Standalone single-file executable:** no Python installation, `.bat` launcher, installer, or adjacent `_internal` folder is required.
3. **Verify checksum:** download `telegramClean-Windows-x64-SHA256.txt` from the release and verify in PowerShell:
   ```powershell
   Get-FileHash .\telegramClean-Windows-x64.exe -Algorithm SHA256
   ```
4. **Windows SmartScreen notice (unsigned binary):** the executable is **not Authenticode-signed**. Windows Defender SmartScreen may display *"Windows protected your PC"* on first launch. Always verify the SHA-256 checksum against the release asset before choosing **More info → Run anyway**.
5. **Run from source (optional):** download the tagged source archive, ensure Python 3.10+ (3.12.10 recommended) is installed, and run `Lancer.bat` or `python desktop.py`. To rebuild the standalone EXE yourself (including with modified LGPLv3 Qt/PySide libraries), see [docs/RC2-DISTRIBUTION.md](docs/RC2-DISTRIBUTION.md) and `scripts/rebuild_windows.ps1`.

---

## Features

- **Native Qt desktop UI** (PySide6 Essentials): English by default, French, Light and Dark themes.
- **Independent session lifecycle:** QR login, phone/code login, two-step verification (2FA), optional Windows Credential Manager storage, disconnect without revoking, or explicit single-session revocation.
- **Automatic transport recovery & safe shutdown:** detects connection drops, reconnects the saved session before scanning, disables mutations until a fresh scan succeeds, and shuts down cleanly on the worker event loop.
- **Smart review & persistent exclusions:** inventory including archived chats, category filters, search, persistent checkboxes, Ctrl/Shift row highlighting, and persistent ID/username/name exclusions.
- **Conservative safety rules:**
  - Owned dialogs, Saved Messages, and Telegram system accounts (`777000`, `42777`) are protected.
  - Pinned suggestions are never auto-checked.
  - Hidden/empty last-seen statuses are never treated as confirmed inactivity.
  - `UserNotParticipantError` triggers a read-only dialog check: already-absent dialogs are reported distinctly as `Already absent` (never counted as newly deleted), while still-present dialogs are marked `Uncertain` without looping or auto-retrying.
- **Resumable queue & audit trail:** pause/resume, stop after current item, live deselection of pending items, CSV simulation export, local JSON queue/history, CSV batch reports, and retry of eligible pending/failed tasks only.
- **Respects Telegram FloodWait** instead of attempting to bypass rate limits.

---

## Get started

1. Obtain your own `API ID` and `API hash` from [my.telegram.org](https://my.telegram.org/).
2. Launch `telegramClean-Windows-x64.exe` (or `Lancer.bat` from source).
3. Sign in via **QR code** (Telegram mobile → Settings → Devices → Link Desktop Device) or **Code**.
4. Click **Scan / refresh**, review checkboxes and exclusions carefully, optionally click **Export plan**, then **Archive selected** or **Clean selected** (requires typing `DELETE` / `SUPPRIMER`).

The legacy Tk 1.2 implementation remains preserved in `cleaner.py`; the Qt desktop entry point is `desktop.py`. Close any older instance before launching a newer version.

---

## Safety and privacy

- **Irreversible deletions:** deleting private chats, leaving groups/channels, or blocking bots acts on your authenticated account and cannot be undone from the tool. Start with a small reviewed selection or use **Archive selected** first.
- **Local storage only:** your Telethon session (`session.session`), review state (`review-v2.json`), and CSV reports reside solely in `%LOCALAPPDATA%\TIL-TelegramCleaner`. API credentials are never written to JSON (optional persistence uses Windows Credential Manager).
- **Never share** session files, CSV reports, JSON state, QR tokens, API keys, or login codes.
- Cached inventory is read-only until you reconnect and run a fresh scan. Queues never auto-resume on startup.

Independent of Telegram and not endorsed by Telegram. Follow Telegram's [API terms](https://core.telegram.org/api/terms). See [SECURITY.md](SECURITY.md), [CHANGELOG.md](CHANGELOG.md), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and [GitHub Releases](https://github.com/mohamedoumarougarba-til227/telegramClean/releases).

---

## License

Original TIL source code is licensed under the [MIT License](LICENSE). Bundled third-party dependencies retain their own respective licenses (including LGPLv3 for Qt/PySide6/Shiboken6 and GPL with distribution exception for PyInstaller); corresponding upstream sources, notices, and rebuild/recombination scripts are published alongside every binary release and can also be exported from inside the application via **Licenses / sources**.

---

## Français

**Utilitaire gratuit et open source de nettoyage et d'organisation de conversations Telegram**, développé par Tout Informatique Lazaret (TIL), Niger.

- **Téléchargement direct Windows x64 (EXE autonome, sans Python ni dossier `_internal`) :** [`telegramClean-Windows-x64.exe` (v2.0.0-rc.2)](https://github.com/mohamedoumarougarba-til227/telegramClean/releases/download/v2.0.0-rc.2/telegramClean-Windows-x64.exe) — [Page de release et empreintes SHA-256](https://github.com/mohamedoumarougarba-til227/telegramClean/releases/tag/v2.0.0-rc.2).
- **Avertissement Windows SmartScreen :** l'exécutable n'est pas signé numériquement (Authenticode). Vérifiez toujours l'empreinte SHA-256 fournie dans `telegramClean-Windows-x64-SHA256.txt` avant exécution.
- **Langue :** sélectionnez **Français** dans l'en-tête de l'application. Consultez [`LISEZ-MOI.txt`](LISEZ-MOI.txt) avant toute suppression.
- **Confidentialité :** votre session et vos journaux restent strictement en local dans `%LOCALAPPDATA%\TIL-TelegramCleaner`.
