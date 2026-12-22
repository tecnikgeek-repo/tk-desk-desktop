"""Windows: compila tk-desk con Nuitka in una cartella (compilato/tk-desk/tk-desk.exe), base del pacchetto per lo Store.

    python -m pip install nuitka "pyside6-essentials==6.12.*" "aiortc<1.18" mss pynput numpy sounddevice certifi \
        winrt-runtime winrt-Windows.ApplicationModel winrt-Windows.ApplicationModel.Activation winrt-Windows.Foundation
    python pacchetti/nuitka/fai_nuitka.py
"""
import glob
import importlib.metadata as m
import os
import re
import shutil
import ssl
import subprocess
import sys

import certifi  # noqa: F401 - se manca una libreria ci si ferma qui
import PySide6

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FUORI = os.path.join(ROOT, "compilato")
v = re.search(r'VERSION = "(.+)"', open(os.path.join(ROOT, "tkdesk", "__init__.py"), encoding="utf-8").read())[1]
shutil.rmtree(FUORI, ignore_errors=True)
subprocess.run([
    sys.executable, "-m", "nuitka", "--standalone", "--msvc=latest", "--assume-yes-for-downloads",
    "--enable-plugin=pyside6", "--include-package=tkdesk",
    "--include-package=aiortc", "--include-package=av", "--include-package=winrt",
    "--include-module=pynput.mouse._win32", "--include-module=pynput.keyboard._win32",
    "--include-module=sounddevice", "--noinclude-dlls=*portaudio64bit-asio.dll",  # la variante ASIO non serve
    "--include-package-data=certifi",
    "--include-package-data=winrt:*.pywinrt",  # tabelle delle funzioni di Windows (avvio con il computer)
    "--include-data-files=assets/tk-desk.ico=assets/tk-desk.ico",
    "--windows-console-mode=disable", "--windows-icon-from-ico=assets/tk-desk.ico",
    "--company-name=TecnikGeek", "--product-name=tk-desk", "--file-description=tk-desk",
    "--copyright=Copyright (C) 2026 Pietro De Filippis (TecnikGeek), AGPL-3.0",
    f"--file-version={v}.0", f"--product-version={v}.0",
    "--output-filename=tk-desk.exe", f"--output-dir={FUORI}", "run.py"], check=True, cwd=ROOT)
d = os.path.join(FUORI, "tk-desk")
os.rename(os.path.join(FUORI, "run.dist"), d)
shutil.rmtree(os.path.join(FUORI, "run.build"), ignore_errors=True)
for c in ("it", "fr", "es", "ru", "zh_CN"):  # testi delle finestre standard di Qt
    shutil.copy(os.path.join(os.path.dirname(PySide6.__file__), "translations", f"qtbase_{c}.qm"), os.path.join(d, "assets"))

# licenze: gli stessi testi del pacchetto ZIP (tools_licenze.py), più Python e Nuitka
subprocess.run([sys.executable, "tools_licenze.py", os.path.join(d, "licenze"), "--store"], check=True, cwd=ROOT)
shutil.copy(os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(d, "licenze", "Python-LICENSE.txt"))
with open(os.path.join(d, "licenze", "COMPONENTI.txt"), "a", encoding="utf-8") as f:
    f.write(f"\nPACCHETTO PER IL MICROSOFT STORE\nPython {sys.version.split()[0]}, {ssl.OPENSSL_VERSION}\n"
            f"Compilato con Nuitka {m.version('nuitka')} (Apache-2.0, https://github.com/Nuitka/Nuitka).\n"
            "Le librerie Qt, PySide6 e FFmpeg sono file separati nella cartella del programma.\n")

# Schermi ad alta risoluzione: Nuitka non lo dichiara nell'exe e la certificazione dello Store lo segnala.
exe = os.path.join(d, "tk-desk.exe")
letto = os.path.join(FUORI, "letto.manifest")
mt = max(glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\10.*\x64\mt.exe"),
         key=lambda p: [int(x) for x in p.split("\\")[-3].split(".")])
subprocess.run([mt, "-nologo", f"-inputresource:{exe};#1", "-manifest",
                os.path.join(ROOT, "pacchetti", "nuitka", "schermi.manifest"), f"-outputresource:{exe};#1"], check=True)
subprocess.run([mt, "-nologo", f"-inputresource:{exe};#1", f"-out:{letto}"], check=True)
testo = open(letto, encoding="utf-8-sig").read()
os.remove(letto)
assert "PerMonitorV2" in testo and "supportedOS" in testo, "dichiarazione per gli schermi non riuscita"
print("COMPILATO", v, sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(d) for f in fs) // 1048576, "MB")
