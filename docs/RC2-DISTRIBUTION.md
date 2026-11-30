# Release candidate 2 packaging and redistribution gate

This is a validation candidate, not yet a public binary release. The original
application code remains MIT. The single-file build extracts native Qt DLLs to a
temporary directory; users cannot rely on replacing adjacent DLLs as with RC1.

Before publishing, audit the actual bundled-files manifest and exact frozen
dependencies, obtain exact corresponding Qt/PySide/Shiboken sources (including
build configuration and relevant third-party sources), verify upstream checksums,
collect all applicable licenses and attribution, and ship the tagged application
source and build scripts so recipients can rebuild against modified compatible
libraries. Under LGPLv3 section 4(d)(0), provide the minimal corresponding
source and corresponding application code in a form suitable for recombining
or relinking with modified library versions, and installation information where
applicable. Verify the rebuild/replacement procedure, including a modified Qt
library, before binary publication. An alternative GPLv3 distribution of the
combined work would require a separate compatibility assessment; do not change
the MIT license of TIL's original code.

The old RC1 publication workflow is historical; it must not be used to publish
RC2. Do not reuse RC1 assets or change its tag. The RC2 public download must be
the standalone EXE, plus SHA-256, source, build provenance and license/source
materials. Native Qt captures must be reviewed visually before publication.

## Rebuild and replace Qt/PySide libraries (Windows x64)

1. Obtain the source at the release tag and the exact dependency/source assets from the release.
2. Install CPython 3.12.10 x64 on a development machine (only required to rebuild).
3. Run `powershell -ExecutionPolicy Bypass -File scripts/rebuild_windows.ps1`.
4. To use a compatible modified library, build the corresponding Qt/PySide sources
   using their included build scripts and official Qt build documentation. Arrange
   replacement files using their paths relative to Python site-packages, e.g.
   `PySide6/Qt6Core.dll` or `shiboken6/shiboken6.abi3.dll`. Run the rebuild script
   with `-QtReplacementDir C:\path\to\modified\libraries`. The script copies
   replacements into the build environment and checks their hashes before bundling.
   Keep ABI-compatible components together. If necessary, start with a new build venv.
5. Launch the resulting `dist/telegramClean-Windows-x64.exe` on Windows; the source
   and spec can also be changed freely. No signature or installation lock prevents
   use of a rebuilt application. The end user does not need Python.

The complete license bundle is also embedded in the application and can be
exported through Licenses / sources. The exact upstream source archives and their
SHA-256 manifest must accompany any published binary. The app does not restrict
reverse engineering for debugging modifications to LGPL libraries. The
corresponding application code includes all build and packaging scripts.
