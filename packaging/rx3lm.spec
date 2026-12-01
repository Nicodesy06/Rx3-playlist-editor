# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: MPL-2.0
# PyInstaller recipe for the RX3 Library Manager desktop app.
#
#   tools/build_toolkit.sh                      # toolkit + module + ARM core
#   pyinstaller --noconfirm packaging/rx3lm.spec
#
# Bundles: our engine (src/rx3lm) and UI, the toolkit's Python code (`app`),
# its runtime resources (mod/, firmware codec) and the PRECOMPILED ARM core, so
# the user needs no compiler. No key, firmware or manufacturer binary is
# bundled: the key is fetched by the user from Pioneer's GPL package at run time.
import json
import os
import pathlib
import subprocess
import sys

repo = pathlib.Path(SPECPATH).parent
toolkit = pathlib.Path(os.environ.get("RX3LM_TOOLKIT", repo / "build" / "toolkit"))
hook = pathlib.Path(os.environ.get("RX3_PREBUILT_HOOK", toolkit / "build" / "librx3_core.so"))
if not hook.is_file():
    raise SystemExit(f"ARM core missing: {hook} (run tools/build_toolkit.sh first)")

datas = [(str(repo / "src/rx3lm/desktop/ui"), "ui"),
         (str(hook), "resources/prebuilt"),
         (str(toolkit / "mod"), "resources/mod"),
         (str(toolkit / "app/firmware/firmware_image.py"), "resources/app/firmware"),
         (str(toolkit / "app/firmware/key_source.json"), "firmware"),
         (__import__("certifi").where(), "certifi"),
         (str(repo / "LICENSE"), "."),
         (str(toolkit / "THIRD_PARTY_NOTICES.md"), "toolkit")]
for catalog in sorted((toolkit / "app/localization").glob("*.json")):
    datas.append((str(catalog), "localization"))

# Utility shows each module's revision; a frozen app reads it from this file.
revisions = {}
for manifest in sorted((toolkit / "mod/modules").glob("*/manifest.json")):
    rev = subprocess.run(["git", "-C", str(toolkit), "log", "-1", "--format=%h", "--",
                          manifest.parent.relative_to(toolkit).as_posix()],
                         capture_output=True, text=True).stdout.strip()
    revisions[json.loads(manifest.read_text(encoding="utf-8"))["id"]] = rev or "rx3lm"
stamp = repo / "build" / "module-revisions.json"
stamp.parent.mkdir(parents=True, exist_ok=True)
stamp.write_text(json.dumps(revisions, sort_keys=True) + "\n", encoding="ascii")
datas.append((str(stamp), "resources/mod"))
version = repo / "build" / "toolkit-version"
version.write_text("rx3lm\n", encoding="ascii")
datas.append((str(version), "resources/mod"))

# Runtime libraries the toolkit imports lazily (inside functions): the build
# must carry them or the key download / image build fails on the user's machine.
REQUIRED = ["cryptography", "pycdlib", "inflate64", "certifi"]
import importlib
for module in REQUIRED:
    try:
        importlib.import_module(module)
    except ImportError:
        raise SystemExit(f"missing build dependency: {module} (pip install -r packaging/requirements-app.txt)")
hidden = REQUIRED + ["cryptography.hazmat.primitives.ciphers",
          "app.runtime.build", "app.runtime.metadata", "app.firmware.key_source",
          "app.localization"]
try:
    import webview  # noqa: F401
    hidden.append("webview")
except ImportError:
    pass

a = Analysis([str(repo / "packaging/launch.py")],
             pathex=[str(repo / "src"), str(toolkit)],
             datas=datas, hiddenimports=hidden,
             excludes=["app.stems", "app.ui", "app.samples", "app.preview", "tkinter"],
             noarchive=False)
pyz = PYZ(a.pure)
icon_ico = str(repo / "packaging/icon.ico")
icon_icns = str(repo / "packaging/icon.icns")
name = "RX3 Library Manager"
if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=False, icon=icon_icns)
    coll = COLLECT(exe, a.binaries, a.datas, name=name)
    app = BUNDLE(coll, name=f"{name}.app", icon=icon_icns, bundle_identifier="io.github.nicodesy06.rx3lm",
                 info_plist={"NSHighResolutionCapable": True, "CFBundleShortVersionString": "0.3.0"})
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=name.replace(" ", "-") if sys.platform != "win32" else name,
              console=False, upx=False, icon=icon_ico)
