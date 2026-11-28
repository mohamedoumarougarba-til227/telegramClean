# TIL — Telegram Cleaner 1.2

Local desktop utility for reviewing and bulk-cleaning your own Telegram dialogs. / Utilitaire local de nettoyage de conversations Telegram, par Tout Informatique Lazaret (TIL).

## Installation (Windows)

1. Install Python 3.10+ with Tkinter from python.org.
2. Obtain your own API ID and API hash at https://my.telegram.org (API development tools).
3. Run `Lancer.bat`. It creates an isolated virtual environment and installs the requirements.
4. Enter credentials locally and click **Connecter**. QR login: Telegram mobile > Settings > Devices > Link Desktop Device. Phone/code and 2FA are supported when Telegram allows them.
5. Set the age threshold and exceptions (exact name, @username or ID, comma-separated). Click **Analyser / Actualiser**. The same authenticated connection is reused.
6. Review categories, selections and optional simulation CSV. Click **Nettoyer**, confirm the summary, then type `SUPPRIMER` to execute.

For Linux/macOS with Tkinter installed: `python3 -m venv .venv`, activate it, install `pip install -r requirements.txt`, then run `python cleaner.py`. Windows is the primary target.

## Rules and safeguards

- Bots: block then delete dialog; channels: leave; old groups: leave when last message is at least six calendar months old (configurable). Recent groups are only eligible with explicit manual opt-in and a fresh scan.
- Deleted accounts: Telegram's deleted flag. Inactive accounts: exact last-seen date older than the threshold; hidden/approximate last-seen is not proof of six months of inactivity.
- Signup notifications: only accessible histories consisting entirely of contact-signup service messages. Archived dialogs are included by the default Telethon dialog listing.
- Protect self, known service accounts, owned groups/channels and exceptions. Pinned suggestions are not automatically checked. Ordinary personal conversations remain protected unless eligible under an explicit rule.
- Sort/filter, visible suggestions and eligible selections, global deselection, category counts, progress, simulation CSV, two-step confirmation and per-dialog CSV report. Filtering does not clear prior selections; the confirmation includes all selected rows. Re-scan after changing the age or manual eligibility settings.
- FloodWait is respected, with countdown and cooperative stop. Re-scan before resuming. An interrupted operation may be partially applied; verify in Telegram. No automatic undo or retry across accounts.

## Security / confidentialité

The app connects directly to Telegram using Telethon. No hosted backend. Never publish API credentials, phone numbers, login codes, QR tokens, session files, reports or personal screenshots. Sessions live in `%LOCALAPPDATA%\TIL-TelegramCleaner` on Windows; new CSV reports are in its `reports` subfolder. Older reports may remain in the parent folder. Closing the window preserves the session; **Révoquer la session** logs out only this tool. Do not run two instances against the same session file. History removal can be irreversible; export important chats first via official Telegram Desktop. No deliberate deletion for other participants (`revoke=False`); groups/channels are left, not globally destroyed. Secret chats and address-book cleanup are out of scope.

## Status

1.1: user-reported Windows QR login and real bulk cleanup; successful bulk operations with FloodWait recovery. 1.2: incremental UI/workflow update; live Telegram/Windows validation pending. No claims of guaranteed cleanup or bypassing Telegram limits. License not yet selected by the repository owner; public visibility alone does not grant an open-source license.
