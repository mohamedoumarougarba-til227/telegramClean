"""Prepare exact legal/source materials before building the Windows candidate.

Fail closed on absent upstream source archives, checksum mismatches, missing
license files, or unexpected Qt modules. Run in the clean build virtualenv.
"""
import hashlib
import importlib.metadata as md
import json
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"release-materials"
OUT.mkdir(exist_ok=True)
SRC=OUT/"sources"
SRC.mkdir(exist_ok=True)
LICENSES=OUT/"licenses"
LICENSES.mkdir(exist_ok=True)
VERSION="6.12.0"
RELEASE="https://github.com/mohamedoumarougarba-til227/telegramClean/releases/tag/v2.0.0-rc.2"

def require(ok,message):
    if not ok:raise RuntimeError(message)

def digest(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()

def download(url,dest,sha):
    if not dest.exists():
        req=urllib.request.Request(url,headers={"User-Agent":"telegramClean-release-materials"})
        with urllib.request.urlopen(req,timeout=120) as response,dest.open("wb") as stream:
            shutil.copyfileobj(response,stream)
    require(digest(dest)==sha.lower(),"Checksum mismatch: "+dest.name)
    return dest

def qt_source(url,sha=None):
    if sha is None:
        with urllib.request.urlopen(url+".mirrorlist",timeout=60) as response:
            html=response.read().decode("utf-8")
        m=re.search(r"SHA-256 Hash.*?([0-9a-f]{64})",html,re.I|re.S)
        require(m,"No official checksum: "+url)
        sha=m.group(1)
    return download(url,SRC/url.rsplit("/",1)[-1],sha)

def notice(name):
    parts=name.replace("\\","/").lower().split("/")
    leaf=parts[-1]
    return ("licenses" in parts or leaf.startswith(("license","licence","copying","notice","copyright"))
            or leaf=="qt_attribution.json")

def copy_notice(name,source,destination):
    path=Path(name.replace("\\","/"))
    require(not path.is_absolute() and ".." not in path.parts and ":" not in name,"Unsafe notice path")
    target=destination/path
    require(target.resolve().is_relative_to(destination.resolve()),"Unsafe notice path")
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open("wb") as stream:shutil.copyfileobj(source,stream)

def archive_notices(path,destination):
    destination.mkdir(parents=True,exist_ok=True)
    count=0
    if tarfile.is_tarfile(path):
        with tarfile.open(path,"r:*") as archive:
            for member in archive:
                if member.isfile() and member.size<4_000_000 and notice(member.name):
                    with archive.extractfile(member) as stream:copy_notice(member.name,stream,destination)
                    count+=1
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                if not member.is_dir() and member.file_size<4_000_000 and notice(member.filename):
                    with archive.open(member) as stream:copy_notice(member.filename,stream,destination)
                    count+=1
    else:raise RuntimeError("Invalid source archive: "+path.name)
    return count

def main():
    require(sys.version_info[:3]==(3,12,10),"Unexpected CPython version")
    require(md.version("PySide6-Essentials")==VERSION and md.version("shiboken6")==VERSION,"Unexpected Qt version")
    sources=[]
    pyside=qt_source("https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/pyside-setup-everywhere-src-6.12.0.tar.xz",
                     "099c1a597cf33c1b000e11cf68a0b82d216fb802bf81726efc720394f10c7751")
    sources.append(pyside)
    for module in ("qtbase","qtsvg","qtimageformats"):
        sources.append(qt_source("https://download.qt.io/archive/qt/6.12/6.12.0/submodules/"+module+"-everywhere-src-6.12.0.tar.xz",
                       "a951bd163c7b80fc6b8c88d7668fb56abf91c152373e13c10666763238131307" if module=="qtbase" else None))
    for archive in sources:
        require(archive_notices(archive,LICENSES/archive.name)>0,"No Qt notices: "+archive.name)
    shutil.copyfile(ROOT/"LICENSE",LICENSES/"telegramClean-MIT.txt")
    shutil.copyfile(ROOT/"THIRD_PARTY_NOTICES.md",LICENSES/"THIRD_PARTY_NOTICES.md")
    python_license=Path(sys.base_prefix)/"LICENSE.txt"
    require(python_license.is_file(),"CPython license unavailable")
    shutil.copyfile(python_license,LICENSES/"CPython-3.12.10-LICENSE.txt")
    pins=[]
    for line in (ROOT/"requirements-lock-windows.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):continue
        name,version=line.split("==")
        dist=md.distribution(name)
        require(dist.version==version,"Dependency version mismatch: "+name)
        pins.append(line)
        dest=LICENSES/(name+"-"+version)
        dest.mkdir(exist_ok=True)
        count=0
        for file in dist.files or []:
            if notice(str(file)):
                source=Path(dist.locate_file(file))
                if source.is_file() and ".." not in Path(str(file)).parts:
                    with source.open("rb") as stream:copy_notice(str(file),stream,dest)
                    count+=1
        if name.lower() in ("pyside6-essentials","shiboken6"):
            continue  # Official, checksum-verified corresponding source already collected.
        with urllib.request.urlopen("https://pypi.org/pypi/"+name+"/"+version+"/json",timeout=60) as response:
            metadata=json.load(response)
        sdist=next((x for x in metadata["urls"] if x["packagetype"]=="sdist"),None)
        require(sdist,"No exact upstream sdist: "+name)
        archive=download(sdist["url"],SRC/sdist["filename"],sdist["digests"]["sha256"])
        sources.append(archive)
        count+=archive_notices(archive,dest/"source")
        require(count,"Missing license text: "+name)
    pinned_names={re.sub(r"[-_.]+","-",p.split("==")[0]).lower() for p in pins}
    installed={re.sub(r"[-_.]+","-",d.metadata["Name"]).lower():d.version for d in md.distributions() if d.metadata and d.metadata["Name"]}
    unpinned=sorted(f"{k}=={v}" for k,v in installed.items() if k!="pip" and k not in pinned_names)
    require(not unpinned,"Unpinned installed dependencies: "+", ".join(unpinned))
    require(any("lgpl" in p.name.lower() for p in LICENSES.rglob("*") if p.is_file()),"Missing LGPL")
    require(any("gpl" in p.name.lower() for p in LICENSES.rglob("*") if p.is_file()),"Missing GPL")
    git_commit=""
    proc=subprocess.run(["git","rev-parse","HEAD"],cwd=ROOT,capture_output=True,text=True)
    if proc.returncode==0:
        git_commit=proc.stdout.strip()
    manifest={
        "application":"telegramClean v2.0.0-rc.2",
        "source_release":RELEASE,
        "git_commit":git_commit,
        "python":"3.12.10",
        "dependencies":pins,
        "source_archives":[{"name":p.name,"sha256":digest(p)} for p in sorted(sources)],
        "qt_modules":["qtbase","qtsvg","qtimageformats"],
    }
    (OUT/"source-manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    shutil.copyfile(ROOT/"docs/RC2-DISTRIBUTION.md",LICENSES/"REBUILD-AND-LICENSE-RIGHTS.md")
    shutil.copyfile(OUT/"source-manifest.json",LICENSES/"source-manifest.json")
    with zipfile.ZipFile(ROOT/"legal-materials.zip","w",zipfile.ZIP_DEFLATED) as z:
        for path in sorted(LICENSES.rglob("*")):
            if path.is_file():z.write(path,path.relative_to(LICENSES).as_posix())
    shutil.copyfile(ROOT/"legal-materials.zip",OUT/"legal-materials.zip")
    # Collect exact sources as individual assets; no dependency wheels or private state.
    print("Collected",len(sources),"verified upstream source archives.")

if __name__=="__main__":main()
