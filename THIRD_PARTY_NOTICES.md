# Third-party notices

TIL's original application code (`cleaner.py`, `desktop.py`, `engine.py`, `state.py`, build/packaging scripts, tests, and documentation) is licensed under the [MIT License](LICENSE). Third-party dependencies are separate works governed by their own licenses.

## Runtime & build components

- **[Telethon](https://github.com/LonamiWebs/Telethon) (`1.46.0`)**: MIT License.
- **[python-qrcode](https://github.com/lincolnloop/python-qrcode) (`8.2`)**: BSD-3-Clause License.
- **[colorama](https://github.com/tartley/colorama) (`0.4.6`)**: BSD-3-Clause License (transitive Windows dependency of `qrcode`).
- **[PySide6-Essentials and shiboken6](https://doc.qt.io/qtforpython-6/licenses.html) (`6.12.0`)** and **Qt (`6.12.0`: `qtbase`, `qtsvg`, `qtimageformats`)**: LGPLv3 / GPL options and component-specific third-party attributions (`qt_attribution.json`). See [Qt LGPL obligations](https://www.qt.io/licensing/open-source-lgpl-obligations), [Qt sources](https://download.qt.io/official_releases/qt/), and [PySide sources](https://code.qt.io/cgit/pyside/pyside-setup.git/).
- **[keyring](https://github.com/jaraco/keyring) (`25.7.0`)** and transitive helpers (`jaraco.classes==3.4.0`, `jaraco.context==6.1.2`, `jaraco.functools==4.6.0`, `more-itertools==11.2.1`, `pywin32-ctypes==0.2.3`): MIT / PSF-2.0 licenses.
- **Cryptography / encoding helpers** (`pyaes==1.6.1`, `pyasn1==0.6.5`, `rsa==4.9.1`): MIT / BSD-2-Clause / Apache-2.0 licenses.
- **[PyInstaller](https://pyinstaller.org/) (`6.22.3`)** and `pyinstaller-hooks-contrib` (`2026.10`) (`altgraph==0.17.5`, `pefile==2024.8.26`, `packaging==26.4`, `setuptools==84.2.1`): GPLv2+ with PyInstaller bootloader exception / MIT / Apache-2.0 / BSD licenses.
- **[CPython](https://www.python.org/) (`3.12.10` x64)** and bundled standard runtime libraries (`python312.dll`, `sqlite3.dll`, `libffi-8.dll`, `libcrypto-3.dll`, `libssl-3.dll`, Windows CRT/UCRT/MSVC redistributable runtime DLLs): PSF-2.0 License, OpenSSL/Apache-2.0, public domain SQLite, and Windows/MSVC system runtime terms.

## Redistribution & LGPLv3 recombination

- Source archives alone do not bundle third-party binaries.
- Every published Windows standalone executable (`telegramClean-Windows-x64.exe`) is accompanied by:
  - the exact corresponding upstream source archives (`*.tar.gz` / `*.tar.xz`) and `source-manifest.json`,
  - `legal-materials.zip` (also embedded inside the executable and exportable via **Licenses / sources** in the UI),
  - `telegramClean.spec`, `requirements-lock-windows.txt`, `scripts/rebuild_windows.ps1`, and [docs/RC2-DISTRIBUTION.md](docs/RC2-DISTRIBUTION.md) so recipients can rebuild and recombine the application with ABI-compatible modified Qt/PySide libraries.
- Reverse engineering for debugging modifications to LGPL libraries is not restricted. No term in the MIT license supersedes third-party license rights.
