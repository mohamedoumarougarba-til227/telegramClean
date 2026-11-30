# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import json
a = Analysis(
    ['desktop.py'], pathex=[], binaries=[], datas=[('legal-materials.zip','.')],
    hiddenimports=['keyring.backends.Windows'],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['PySide6.QtPdf','PySide6.QtPdfWidgets','PySide6.QtWebEngineCore',
              'PySide6.QtWebEngineWidgets','PySide6.QtWebEngineQuick','PySide6.QtQml',
              'PySide6.QtQuick','PySide6.QtMultimedia','PySide6.QtMultimediaWidgets'],
    noarchive=False,
)
# The imageformat PDF plugin can pull in QtPdf even without an import.
def unwanted(entry):
    name=Path(entry[0]).name.lower()
    # No application QTranslator, OpenGL widget or Qt OpenSSL client is used.
    return (name in ('qpdf.dll','qt6pdf.dll','qt6pdfwidgets.dll','opengl32sw.dll',
                     'qopensslbackend.dll','libcrypto-3-x64.dll','libssl-3-x64.dll')
            or name.startswith('qt6webengine') or name.endswith('.qm'))
a.binaries=[x for x in a.binaries if not unwanted(x)]
a.datas=[x for x in a.datas if not unwanted(x)]
Path('build').mkdir(exist_ok=True)
Path('build/bundled-files.json').write_text(json.dumps(sorted(x[0] for x in list(a.binaries)+list(a.datas)),indent=2),encoding='utf-8')
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='telegramClean-Windows-x64',
          debug=False,bootloader_ignore_signals=False,strip=False,upx=False,console=False)
