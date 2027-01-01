# Crea <dist>\tk-desk-<ver>-windows.zip (aggiornamento), <dist>\tk-desk-<ver>-portatile.zip (cartella da estrarre)
# e <dist>\tk-desk-setup-<ver>.exe (installazione). Modello: tk-iscrizioni.
# Venv: .venv del progetto se c'è, altrimenti $env:TKDESK_VENV (predefinito C:\dev\venv-tkdesk).
# Dist: $env:TKDESK_DIST (predefinito C:\dev\tk-desk-dist), fuori da Dropbox: i pacchetti pesano.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$version = (Select-String -Path 'tkdesk\__init__.py' -Pattern 'VERSION = "(.+)"').Matches[0].Groups[1].Value
$stageRoot = Join-Path $env:TEMP 'tkdesk-stage'
$stage = Join-Path $stageRoot 'app'
$dist = if ($env:TKDESK_DIST) { $env:TKDESK_DIST } else { 'C:\dev\tk-desk-dist' }
$venv = if (Test-Path (Join-Path $root '.venv')) { Join-Path $root '.venv' } elseif ($env:TKDESK_VENV) { $env:TKDESK_VENV } else { 'C:\dev\venv-tkdesk' }

# Smart App Control blocca .venv\Scripts\python.exe (lanciatore non firmato): Python di base + librerie del venv,
# PYTHONPATH solo per la durata della chiamata (il collaudo del pacchetto non deve vedere le librerie del venv)
$venvHome = ((Get-Content (Join-Path $venv 'pyvenv.cfg') | Where-Object { $_ -match '^home\s*=' }) -replace '^home\s*=\s*', '').Trim()
# uv mette una giunzione al posto della cartella: via SSH Windows non la attraversa
$venvHomeVera = (Get-Item $venvHome).Target
if ($venvHomeVera) { $venvHome = @($venvHomeVera)[0] }
$venvPy = $venvHome + '\python.exe'
function VenvPy { $env:PYTHONPATH = Join-Path $venv 'Lib\site-packages'; try { & $venvPy @args } finally { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } }
Write-Host "== tk-desk ${version} (venv $venv)"
if (Test-Path $stageRoot) { Remove-Item $stageRoot -Recurse -Force }
New-Item -ItemType Directory -Force $stage | Out-Null
New-Item -ItemType Directory -Force $dist | Out-Null

function Robo($src, $dst, [string[]]$extra) {
    # /R /W: senza, un file illeggibile fa riprovare robocopy all'infinito e la build resta appesa
    & robocopy $src $dst /E /R:2 /W:2 /NFL /NDL /NJH /NJS /NP @extra | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy fallito ($LASTEXITCODE): $src" }
}

# icona
VenvPy tools_make_icon.py | Out-Null
if (-not (Test-Path 'assets\tk-desk.ico')) { throw 'Icona non generata' }

# Python ridotto (senza tkinter, test, pip...) + le librerie di tk-desk + solo le parti di PySide6 che servono
$homeLine = Get-Content "$venv\pyvenv.cfg" | Where-Object { $_ -match '^home\s*=' }
$pyHome = ($homeLine -replace '^home\s*=\s*', '').Trim()
# uv mette una giunzione al posto della cartella: via SSH Windows non la attraversa («punto di montaggio non attendibile»)
$pyTarget = (Get-Item $pyHome).Target
if ($pyTarget) { $pyHome = @($pyTarget)[0] }
# Controllo intelligente delle app di Windows blocca i Python non firmati (es. quelli che scarica uv):
# nel pacchetto va solo il Python ufficiale di python.org, firmato dalla Python Software Foundation
$pyDll = Get-ChildItem $pyHome -File | Where-Object { $_.Name -match '^python3\d+\.dll$' } | Select-Object -First 1
if (-not $pyDll -or (Get-AuthenticodeSignature $pyDll.FullName).Status -ne 'Valid') {
    throw "Il Python del venv ($pyHome) non è firmato: Controllo intelligente delle app lo bloccherebbe. Rifai il venv con il Python ufficiale di python.org: uv venv --python 'C:\Program Files\Python313\python.exe' <venv>"
}
$py = Join-Path $stage 'python'
Robo $pyHome $py @('/XD', 'test', 'tests', 'idlelib', 'tkinter', 'turtledemo', 'tcl', 'include', 'libs', 'Scripts',
                   'ensurepip', 'lib2to3', 'site-packages', '__phello__', 'pydoc_data',
                   '/XF', '*.pdb', '_tkinter.pyd', 'tcl*.dll', 'tk*.dll', 'EXTERNALLY-MANAGED')
$sp = "$venv\Lib\site-packages"
$dsp = Join-Path $py 'Lib\site-packages'
New-Item -ItemType Directory -Force $dsp | Out-Null
# WebRTC (aiortc e quello che si porta dietro), cattura dello schermo, mouse e tastiera, certificati
$pacchetti = @('shiboken6', 'certifi', 'aiortc', 'aioice', 'av', 'av.libs', 'cryptography', 'OpenSSL', 'cffi',
               'pycparser', 'pylibsrtp', 'google_crc32c', 'pyee', 'ifaddr', 'dns', 'numpy', 'numpy.libs', 'mss', 'pynput',
               '_sounddevice_data')
foreach ($p in $pacchetti) {
    if (-not (Test-Path "$sp\$p")) { throw "Libreria mancante nel venv: $p" }
    Robo "$sp\$p" "$dsp\$p" @('/XD', '__pycache__', 'tests', 'testing')
}
foreach ($f in @('_cffi_backend.cp313-win_amd64.pyd', 'six.py', 'typing_extensions.py', 'sounddevice.py', '_sounddevice.py')) {
    Get-ChildItem $sp -File -Filter $f | ForEach-Object { Copy-Item $_.FullName $dsp }
}
# i metadati (alcune librerie leggono la propria versione con importlib.metadata)
$meta = @('shiboken6', 'pyside6', 'certifi', 'aiortc', 'aioice', 'av', 'cryptography', 'pyopenssl', 'cffi', 'pycparser',
          'pylibsrtp', 'google_crc32c', 'pyee', 'ifaddr', 'dnspython', 'numpy', 'mss', 'pynput', 'six', 'typing_extensions',
          'sounddevice')
Get-ChildItem $sp -Directory -Filter '*.dist-info' | Where-Object { $meta -contains (($_.Name -split '-')[0].ToLower()) } |
    ForEach-Object { Robo $_.FullName "$dsp\$($_.Name)" @() }
$ps = "$sp\PySide6"
$dps = "$dsp\PySide6"
New-Item -ItemType Directory -Force $dps | Out-Null
$files = @('pyside6.abi3.dll', 'QtCore.pyd', 'QtGui.pyd', 'QtWidgets.pyd', 'Qt6Core.dll', 'Qt6Gui.dll', 'Qt6Widgets.dll',
           'Qt6Svg.dll')
Get-ChildItem $ps -File | Where-Object {
    $_.Extension -eq '.py' -or $files -contains $_.Name -or $_.Name -match '^(msvcp140|vcruntime140|concrt140)'
} | ForEach-Object { Copy-Item $_.FullName $dps }
foreach ($plug in @('platforms\qwindows.dll', 'platforms\qoffscreen.dll', 'styles\qmodernwindowsstyle.dll',
                    'iconengines\qsvgicon.dll', 'imageformats\qjpeg.dll', 'imageformats\qico.dll', 'imageformats\qsvg.dll')) {
    $srcp = Join-Path "$ps\plugins" $plug
    if (Test-Path $srcp) {
        $dstp = Join-Path "$dps\plugins" $plug
        New-Item -ItemType Directory -Force (Split-Path $dstp) | Out-Null
        Copy-Item $srcp $dstp
    }
}
New-Item -ItemType Directory -Force "$dps\translations" | Out-Null
foreach ($c in 'it', 'fr', 'es', 'ru', 'zh_CN') {  # testi delle finestre standard di Qt
    Copy-Item "$ps\translations\qtbase_$c.qm" "$dps\translations\" -ErrorAction Stop
}

Robo 'tkdesk' "$stage\tkdesk" @('/XD', '__pycache__')
New-Item -ItemType Directory -Force "$stage\assets" | Out-Null
Copy-Item 'assets\tk-desk.ico' "$stage\assets\"
Copy-Item 'run.py' $stage
# testi delle licenze accanto a run.py: AGPL di tk-desk, licenze dei componenti inclusi (dai *.dist-info) e COMPONENTI.txt
$env:PYTHONIOENCODING = 'utf-8'
VenvPy tools_licenze.py "$stage\licenze"
if ($LASTEXITCODE -ne 0 -or -not (Test-Path "$stage\licenze\COPYING-AGPL-3.0.txt") -or -not (Test-Path "$stage\licenze\COMPONENTI.txt")) {
    throw 'Cartella licenze non creata'
}
& "$py\python.exe" -m compileall -q "$py\Lib" 2>$null | Out-Null
# il codice di tk-desk va nel pacchetto SOLO compilato: .pyc accanto ai moduli (-b), sorgenti tolti
& "$py\python.exe" -m compileall -q -b "$stage\tkdesk" 2>$null | Out-Null
Get-ChildItem "$stage\tkdesk" -Recurse -File -Filter '*.py' | Remove-Item -Force
Get-ChildItem "$stage\tkdesk" -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
if (Get-ChildItem "$stage\tkdesk" -Recurse -File -Filter '*.py') { throw 'Nel pacchetto sono rimasti dei sorgenti .py' }

# verifica 1: prove del motore con il Python del pacchetto (due tk-desk in locale, sessione WebRTC vera)
Robo 'tests' "$stage\tests" @('/XD', '__pycache__', '/XF', '*.png', '*.txt', '*.csv')
$env:PYTHONIOENCODING = 'utf-8'
$env:QT_QPA_FONTDIR = "$env:WINDIR\Fonts"  # PySide6 ridotto: senza, Qt scrive un avviso su stderr e PS5 lo prende per errore
$ErrorActionPreference = 'Continue'  # gli avvisi di Qt su stderr non sono errori
$out = & "$py\python.exe" "$stage\tests\test_core.py" 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { throw "Prove del motore fallite:`n$out" }
Write-Host "   prove del motore OK (WebRTC, conferma locale, password che cambia, comandi, file, appunti, registrazione, accesso non presidiato)"
$out = & "$py\python.exe" "$stage\tests\test_finestre.py" 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { throw "Prove delle finestre fallite:`n$out" }
Write-Host "   prove delle finestre OK (benvenuto, licenze, informazioni, impostazioni, Accetta/Rifiuta)"
$out = & "$py\python.exe" "$stage\tests\test_appunti.py" 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { throw "Prove del copia e incolla fallite:`n$out" }
Write-Host "   prove del copia e incolla OK (testo, immagini, file, cartelle, permessi, clic attraverso la barra, guide)"
$ErrorActionPreference = 'Stop'
Remove-Item "$stage\tests" -Recurse -Force
Remove-Item "$py\python.exe"

# verifica 2: avvio reale dal runtime ridotto (finestra principale + sessione con schermo di prova)
$shot = Join-Path $stageRoot 'selftest.png'
$p = Start-Process "$py\pythonw.exe" -ArgumentList "`"$stage\run.py`"", '--selftest', "`"$shot`"" -PassThru
if (-not $p.WaitForExit(90000)) { Stop-Process -Id $p.Id -Force; throw 'Selftest in timeout' }
if (-not (Test-Path $shot) -or -not (Test-Path "$stageRoot\selftest.txt")) { throw 'Selftest fallito: il pacchetto non avvia tk-desk o la sessione non arriva' }
Copy-Item $shot (Join-Path $dist "selftest-$version.png") -Force
Remove-Item $shot, "$stageRoot\selftest.txt"
Write-Host "   selftest del pacchetto OK (finestra + sessione con video)"
Get-ChildItem $stage -Recurse -Directory -Filter 'Dati' | Remove-Item -Recurse -Force

$zipCode = "import os,sys,zipfile`nsrc,dst=sys.argv[1],sys.argv[2]`nwith zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:`n  for d,_,fs in os.walk(src):`n    for f in fs:`n      p=os.path.join(d,f); z.write(p, os.path.relpath(p,src).replace(os.sep,'/'))"
$updateZip = Join-Path $dist "tk-desk-$version-windows.zip"
& "$pyHome\python.exe" -c $zipCode $stage $updateZip
if ($LASTEXITCODE -ne 0) { throw 'ZIP aggiornamento fallito' }
# nello ZIP devono esserci le licenze e le librerie comuni (licenza, verifica della firma degli aggiornamenti)
$checkCode = "import sys,zipfile`nn=set(zipfile.ZipFile(sys.argv[1]).namelist())`nm=[x for x in ('licenze/COPYING-AGPL-3.0.txt','licenze/COMPONENTI.txt','licenze/LGPL-3.0.txt','tkdesk/tk_licenza.pyc','tkdesk/tk_licenza_qt.pyc','tkdesk/tk_aggiornamento.pyc') if x not in n]`nprint('mancano: '+', '.join(m) if m else 'ok')`nsys.exit(1 if m else 0)"
$check = & "$pyHome\python.exe" -c $checkCode $updateZip
if ($LASTEXITCODE -ne 0) { throw "ZIP incompleto: $check" }
Write-Host "   ZIP con licenze e librerie comuni: $check"

$pack = Join-Path $stageRoot "pack\tk-desk-$version"
New-Item -ItemType Directory -Force "$pack\Dati" | Out-Null
Set-Content -Path "$pack\Dati\.tieni" -Value '' -Encoding ASCII
Robo $stage "$pack\app" @()
$cmd = Get-Content "$PSScriptRoot\Avvia tk-desk.cmd" -Raw
[IO.File]::WriteAllText("$pack\Avvia tk-desk.cmd", ($cmd -replace "`r?`n", "`r`n"), [Text.Encoding]::ASCII)
$readme = Get-Content "$PSScriptRoot\Leggimi.txt" -Raw -Encoding UTF8
[IO.File]::WriteAllText("$pack\Leggimi.txt", ($readme -replace "`r?`n", "`r`n"), (New-Object Text.UTF8Encoding($true)))
$portZip = Join-Path $dist "tk-desk-$version-portatile.zip"
& "$pyHome\python.exe" -c $zipCode (Join-Path $stageRoot 'pack') $portZip
if ($LASTEXITCODE -ne 0) { throw 'ZIP portatile fallito' }
$sizeKb = [int]((Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
$map = [ordered]@{
    NAME = 'tk-desk'
    SLUG = 'tk-desk'
    TAGLINE = 'controllo remoto e assistenza'
    SUBDIR = 'app'
    DATADIR = 'Dati'
    ICON = 'tk-desk.ico'
    ACCENT = '#059669'
    UNINSTALL = 'cmd'
    UNINSTALLKEY = 'tk-desk'
    LNK = 'tk-desk'
    LEGACYLNK = ''
    LAUNCHSCHEMA = ''
    ITEMS = ''
    VERSION = $version
    SIZEKB = "$sizeKb"
}
# --- ZIP di installazione: niente setup.exe, Controllo intelligente delle app di Windows lo blocca (exe nuovo e non
#     firmato). Installa tk_installa.py col pythonw.exe del pacchetto, firmato. Impostazioni prese da $map.
$cfgInstalla = @{ versione = $version; nome = $map.NAME; slug = $map.SLUG; motto = [string]$map.TAGLINE; accento = $map.ACCENT
    icona = $map.ICON; dati = $map.DATADIR; collegamento = $map.LNK; collegamento_vecchio = $map.LEGACYLNK; chiave = $map.UNINSTALLKEY }
foreach ($k in @{ REGKEYS = 'chiavi_registro'; REGAPPS = 'app_registrate'; EXTRADATA = 'dati_extra' }.GetEnumerator()) {
    if ($map.Contains($k.Key) -and $map[$k.Key]) { $cfgInstalla[$k.Value] = @(([string]$map[$k.Key]).Split(';') | Where-Object { $_ }) }
}
$installZip = & "$env:USERPROFILE\Dropbox\CLAUDE\tk-software\librerie\tk_zip_installa.ps1" -Stage $stage -Dist $dist -PyHome $pyHome -Cfg $cfgInstalla

$sha = (Get-FileHash $updateZip -Algorithm SHA256).Hash.ToLower()
Write-Host "== Creati:`n   $portZip ($([math]::Round((Get-Item $portZip).Length/1MB,1)) MB)`n   $updateZip`n   sha256 aggiornamento: $sha"
Remove-Item $stageRoot -Recurse -Force
