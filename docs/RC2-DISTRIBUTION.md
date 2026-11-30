# Release candidate 2 packaging and redistribution gate

This document describes the packaging, source compliance, and rebuild/recombination workflow for `telegramClean 2.0.0-rc.2` (Windows x64 standalone pre-release). The original application code remains MIT-licensed.

Because the single-file executable bundles native Qt DLLs internally and unpacks them to a temporary directory at runtime, users cannot rely on replacing adjacent DLLs on disk as in an `--onedir` layout. Therefore, every binary release ships together with:

1. The exact tagged application source and build/packaging scripts (`telegramClean.spec`, `requirements-lock-windows.txt`, `scripts/rebuild_windows.ps1`, `scripts/collect_release_materials.py`, `scripts/audit_bundle.py`).
2. All 22 verified upstream corresponding source archives (`pyside-setup`, `qtbase`, `qtsvg`, `qtimageformats`, and every pinned Python package sdist including `colorama`), plus `source-manifest.json`.
3. `legal-materials.zip` containing all collected license texts, Qt attribution files (`qt_attribution.json`), CPython 3.12.10 license, MIT license, `THIRD_PARTY_NOTICES.md`, and this rebuild guide (also embedded inside the EXE and exportable via **Licenses / sources**).
4. `BUILD-PROVENANCE.txt` and `telegramClean-Windows-x64-SHA256.txt` linking the executable hash to the exact Git commit and CI run.

The legacy RC1 publication workflow is obsolete and disabled. Do not reuse RC1 assets or modify the `v2.0.0-rc.1` tag. The executable is not Authenticode-signed (`unsigned`).

## Rebuild and replace Qt/PySide libraries (Windows x64)

1. Obtain the source at tag `v2.0.0-rc.2` and the matching release materials.
2. Install CPython 3.12.10 x64 on a development machine (only required to rebuild; end users running `telegramClean-Windows-x64.exe` do not need Python).
3. Run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/rebuild_windows.ps1
   ```
4. To recombine with ABI-compatible modified Qt/PySide/Shiboken libraries built from the corresponding sources, place the replacement files using paths relative to Python `site-packages` (for example `PySide6/Qt6Core.dll`, `PySide6/Qt6Svg.dll`, or `shiboken6/shiboken6.abi3.dll`) and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/rebuild_windows.ps1 -QtReplacementDir C:\path\to\modified\libraries
   ```
   The rebuild script copies each replacement into `.release-venv`, verifies its SHA-256 hash before bundling, builds `dist/telegramClean-Windows-x64.exe`, and runs `scripts/audit_bundle.py`. Keep ABI-compatible components together (or start from a fresh `.release-venv`).
5. Launch `dist/telegramClean-Windows-x64.exe` directly on Windows. No signature or installation lock restricts running a modified build.

This recombination procedure is verified automatically in CI (`verify-lgpl-recombination` job in `.github/workflows/windows.yml`) by replacing `PySide6/Qt6Svg.dll` with a modified ABI-compatible binary, confirming the modified DLL hash inside the rebuilt EXE archive, and passing the isolated `--smoke-test` execution.

The application does not restrict reverse engineering for debugging modifications to LGPL libraries.
