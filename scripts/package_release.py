"""Package only the known successful CI artifact for the immutable RC tag.

Collect upstream license files and mirror the exact Qt/PySide source archives.
Unknown native Qt modules or missing upstream license materials stop publication.
No Telegram session, settings, credentials, or report is read.
"""
import hashlib
import importlib.metadata as md
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

TAG = "v2.0.0-rc.1"
BASE = Path("verified-build")
OUT = Path("release-out")
OUT.mkdir(exist_ok=True)
WORK = Path("release-package")
WORK.mkdir(exist_ok=True)
RELEASE = "https://github.com/mohamedoumarougarba-til227/telegramClean/releases/tag/" + TAG
QT_VERSION = "6.12.0"
PYSIDE_VERSION = "6.12.0"

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def get(url, target):
    req = urllib.request.Request(url, headers={"User-Agent": "telegramClean-release-packager"})
    with urllib.request.urlopen(req, timeout=120) as src, target.open("wb") as dst:
        shutil.copyfileobj(src, dst)

def official_source(url, expected=None):
    name = url.rsplit("/", 1)[-1]
    target = OUT / name
    if expected is None:
        meta = urllib.request.urlopen(url + ".mirrorlist", timeout=60).read().decode("utf-8")
        m = re.search(r"SHA-256 Hash.*?([0-9a-f]{64})", meta, re.I | re.S)
        require(m, "No official SHA-256 for " + name)
        expected = m.group(1).lower()
    get(url, target)
    require(digest(target) == expected, "Source checksum mismatch: " + name)
    require(tarfile.is_tarfile(target), "Invalid source archive: " + name)
    return target

original = BASE / "telegramClean-Windows-candidate.zip"
checksum = (BASE / "SHA256.txt").read_text(encoding="utf-8-sig")
match = re.search(r"\b[0-9A-Fa-f]{64}\b", checksum)
require(match and digest(original) == match.group().lower(), "CI artifact checksum mismatch")
with zipfile.ZipFile(original) as z:
    for item in z.infolist():
        p = Path(item.filename.replace("\\", "/"))
        require(not p.is_absolute() and ".." not in p.parts and ":" not in item.filename,
                "Unsafe ZIP member")
    z.extractall(WORK)
app = WORK / "telegramClean"
require((app / "telegramClean.exe").is_file(), "Expected executable missing")
require((app / "_internal").is_dir(), "Runtime directory missing")
for path in app.rglob("*"):
    require(not path.name.lower().endswith((".session", ".session-journal", ".sqlite", ".sqlite3", ".db", ".csv"))
            and path.name.lower() not in ("review-v2.json", ".env", "session.session"), "Private file found")

frozen = (app / "dependencies.txt").read_text(encoding="utf-8-sig")
pins = {}
for line in frozen.splitlines():
    if not line.strip():
        continue
    m = re.fullmatch(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+!-]+)", line.strip())
    require(m, "Unpinned dependency in build provenance")
    pins[m.group(1).lower().replace("_", "-")] = m.group(2)
require(pins.get("pyside6") == PYSIDE_VERSION and pins.get("shiboken6") == PYSIDE_VERSION,
        "Unexpected Qt binding version")
# Inspect the actual shipped Qt DLL set; fail closed for a new module.
qtbase = {"core", "gui", "widgets", "network", "opengl", "openglwidgets",
          "printsupport", "sql", "test", "xml", "dbus", "concurrent", "uitools"}
modules = {"qtbase"}
for dll in app.rglob("*.dll"):
    m = re.fullmatch(r"Qt6(.+)\.dll", dll.name, re.I)
    if not m:
        continue
    name = m.group(1).lower()
    if name in qtbase:
        continue
    if name in ("svg", "svgwidgets"):
        modules.add("qtsvg")
    else:
        raise RuntimeError("Unreviewed native Qt module: " + dll.name)
# Qt imageformat plugin sources are included if the wheel shipped them.
if any(p.name.lower() in ("qwebp.dll", "qtiff.dll", "qicns.dll", "qtga.dll", "qwbmp.dll", "qdds.dll", "qjp2.dll", "qmng.dll") for p in app.rglob("*.dll")):
    modules.add("qtimageformats")

pyside = official_source(
    "https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/pyside-setup-everywhere-src-6.12.0.tar.xz",
    "099c1a597cf33c1b000e11cf68a0b82d216fb802bf81726efc720394f10c7751")
archives = [pyside]
for module in sorted(modules):
    name = module + "-everywhere-src-" + QT_VERSION + ".tar.xz"
    archives.append(official_source(
        "https://download.qt.io/archive/qt/6.12/6.12.0/submodules/" + name,
        "a951bd163c7b80fc6b8c88d7668fb56abf91c152373e13c10666763238131307" if module == "qtbase" else None))
licenses = app / "third-party-licenses"
licenses.mkdir(exist_ok=True)

def is_notice(name):
    parts = name.lower().replace("\\", "/").split("/")
    leaf = parts[-1]
    return "licenses" in parts or leaf.startswith(("license", "copying", "notice", "copyright")) or leaf == "qt_attribution.json"

# Use the exact CI dependency versions. Preserve notices from installed packages.
req = WORK / "exact-build-dependencies.txt"
req.write_text(frozen, encoding="utf-8")
subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(req)], check=True)
for name, version in sorted(pins.items()):
    dist = md.distribution(name)
    require(dist.version == version, "Dependency mismatch: " + name)
    found = 0
    for file in dist.files or []:
        if is_notice(str(file)):
            p = Path(dist.locate_file(file))
            if p.is_file():
                dst = licenses / (name + "-" + version) / str(file).replace("..", "_").replace(":", "_")
                # Dist metadata paths are relative; do not trust absolute paths.
                require(dst.resolve().is_relative_to(licenses.resolve()), "Unsafe notice path")
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, dst)
                found += 1
    if not found:
        # The exact Qt/PySide source archives below supply those license texts.
        require(name.startswith(("pyside6", "shiboken6")), "No license file found for " + name)

python_license = Path(sys.base_prefix) / "LICENSE.txt"
require(python_license.is_file(), "CPython license unavailable")
shutil.copyfile(python_license, licenses / "CPython-3.12.10-LICENSE.txt")
for archive in archives:
    count = 0
    with tarfile.open(archive, "r:xz") as tar:
        for member in tar:
            if member.isfile() and member.size <= 2_000_000 and is_notice(member.name):
                p = Path(member.name)
                require(not p.is_absolute() and ".." not in p.parts, "Unsafe notice name")
                dst = licenses / archive.name.removesuffix(".tar.xz") / p
                dst.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as src, dst.open("wb") as out:
                    shutil.copyfileobj(src, out)
                count += 1
    require(count, "Source archive has no notices: " + archive.name)
require(any("lgpl" in p.name.lower() for p in licenses.rglob("*") if p.is_file()), "Missing LGPL text")
require(any("gpl" in p.name.lower() for p in licenses.rglob("*") if p.is_file()), "Missing GPL text")

sources = [
    "telegramClean 2.0.0-rc.1 — third-party source materials",
    "Application code: " + RELEASE,
    "Qt and PySide/Shiboken are unmodified upstream binary wheel components.",
    "The corresponding upstream source archives below are mirrored as release assets.",
    "The license directory includes collected dependency notices and Qt attribution files.",
    "Qt/PySide LGPL rights are preserved: replace the adjacent shared libraries with",
    "ABI-compatible modified builds; reverse engineering for debugging such modifications",
    "is permitted. Rebuild the app with the tagged source and dependencies.txt using",
    "python -m PyInstaller --noconfirm --clean --onedir --windowed --name telegramClean desktop.py.",
    "The original app is MIT-licensed. No restriction on redistribution or modification",
    "in the app license supersedes the terms of the included third-party licenses.",
    "The executable is unsigned; this is a candidate, not a stable release.",
    "",
]
for archive in archives:
    sources += [archive.name + "  SHA-256 " + digest(archive), RELEASE + "/download/" + archive.name]
# Use correct GitHub asset URL form.
sources = [line.replace("/releases/tag/" + TAG + "/download/", "/releases/download/" + TAG + "/") for line in sources]
notice = "\n".join(sources) + "\n"
(OUT / "THIRD-PARTY-SOURCES.txt").write_text(notice, encoding="utf-8")
(app / "THIRD-PARTY-SOURCES.txt").write_text(notice, encoding="utf-8")
(app / "BUILD-PROVENANCE.txt").write_text(
    "CI run: 46112582910\nOriginal archive SHA-256: " + digest(original)
    + "\nTagged commit: 0333fe3cf4cc1fb7261bd8bd3feb80ac89c11bef\n", encoding="utf-8")
portable = OUT / "telegramClean-2.0.0-rc.1-Windows-x64.zip"
with zipfile.ZipFile(portable, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for p in sorted(app.rglob("*")):
        if p.is_file():
            z.write(p, p.relative_to(WORK).as_posix())
with zipfile.ZipFile(portable) as z:
    require(z.testzip() is None, "Corrupt output ZIP")
(OUT / "telegramClean-Windows-x64-SHA256.txt").write_text(
    digest(portable) + "  " + portable.name + "\n", encoding="ascii")
print("Release package prepared; publish the source archives before the binary.")
