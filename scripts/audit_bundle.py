"""Reject unknown Qt components, private data and forbidden modules."""
import json
import re
from pathlib import Path
manifest=json.loads(Path("build/bundled-files.json").read_text(encoding="utf-8"))
allowed={"core","gui","network","svg","widgets","opengl","openglwidgets","printsupport","sql","test","xml","dbus","concurrent","uitools"}
plugins={"qtuiotouchplugin.dll","qsvgicon.dll","qgif.dll","qicns.dll","qico.dll","qjpeg.dll","qsvg.dll","qtga.dll","qtiff.dll","qwbmp.dll","qwebp.dll","qnetworklistmanager.dll","qdirect2d.dll","qminimal.dll","qoffscreen.dll","qwindows.dll","qmodernwindowsstyle.dll","qcertonlybackend.dll","qschannelbackend.dll"}
for raw in manifest:
    path=raw.replace("\\","/").lower()
    name=path.rsplit("/",1)[-1]
    if name.endswith((".session",".session-journal",".sqlite",".sqlite3",".db",".csv")) or name in ("review-v2.json",".env"):
        raise RuntimeError("Private file in bundle: "+raw)
    m=re.fullmatch(r"qt6(.+)\.dll",name)
    if m and m.group(1) not in allowed:raise RuntimeError("Unreviewed Qt module: "+raw)
    if "/plugins/" in path and name.endswith(".dll") and name not in plugins:
        raise RuntimeError("Unreviewed Qt plugin: "+raw)
    if name in ("opengl32sw.dll","qopensslbackend.dll","libcrypto-3-x64.dll","libssl-3-x64.dll") or name.endswith(".qm"):
        raise RuntimeError("Unreviewed optional runtime: "+raw)
assert "legal-materials.zip" in manifest
print("Qt bundle manifest gate passed.")
