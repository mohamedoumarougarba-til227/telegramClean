# Changelog

## [2.0.0-rc.2] - 2026-11-30 (Pre-release)

### Fixed
- Restored transport status tracking, automatic session reconnection before fresh scans, and clean async shutdown (`disconnect()` executed inside the worker event loop).
- Handled `UserNotParticipantError` safely during deletions: performs a read-only dialog refresh to distinguish confirmed `Already absent` dialogs from still-present dialogs (marked `Uncertain` without retry loops or miscounting failures as deletions), while preserving prior partial results such as bot blocks.
- Fixed retry filtering so `uncertain`, `done`, and `already_absent` items are never replayed automatically.
- Improved French interface layout and status translations.

### Packaging & Legal Compliance
- Switched Windows distribution to a single-file standalone executable (`telegramClean-Windows-x64.exe`, ~35.6 MB using `PySide6-Essentials`), excluding unused Qt PDF/WebEngine/Qml/Quick/Multimedia/translation payloads.
- Added automated bundle auditing (`scripts/audit_bundle.py`), full upstream corresponding-source collection with SHA-256 verification (`scripts/collect_release_materials.py`), pinned Windows lockfile including `colorama==0.4.6`, and embedded `legal-materials.zip` exportable from **Licenses / sources**.
- Added CI verification of LGPLv3 library recombination (`scripts/rebuild_windows.ps1 -QtReplacementDir` with modified `Qt6Svg.dll` verified inside the rebuilt EXE).
- Replaced legacy RC1 auto-publish workflow with an explicit, tag-verified, non-overwriting `workflow_dispatch` release workflow.

### Documentation
- Added native Qt demo screenshots (light, dark, French, search, exclusions, active batch, history) in `assets/screenshots/`.
- Updated `README.md`, `LISEZ-MOI.txt`, `THIRD_PARTY_NOTICES.md`, and `docs/RC2-DISTRIBUTION.md`.

## [2.0.0-rc.1] - 2026-11-28 (Pre-release, superseded by 2.0.0-rc.2)
- Introduced PySide6 Qt desktop UI (`desktop.py`), modular engine (`engine.py`), and persistent local JSON queue/history (`state.py`).
- Published as a tagged source release (`v2.0.0-rc.1`); legacy Tk 1.2 preserved in `cleaner.py`.

## [1.2] - Historical baseline
- Original Tkinter desktop implementation (`cleaner.py`).
