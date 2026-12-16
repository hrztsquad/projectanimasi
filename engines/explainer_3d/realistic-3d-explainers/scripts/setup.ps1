# Realistic 3D Explainers - one-time setup on Windows. Safe to run again.
#   powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.claude\skills\realistic-3d-explainers\scripts\setup.ps1"
$ErrorActionPreference = "Stop"
$skill = Split-Path -Parent $PSScriptRoot
Write-Host "Realistic 3D Explainers setup ($skill)" -ForegroundColor Cyan
$ok = $true

# 1. tools that must already be there
foreach ($tool in @("node", "ffmpeg", "ffprobe")) {
  if (Get-Command $tool -ErrorAction SilentlyContinue) { Write-Host "${tool}: ok" -ForegroundColor Green }
  else { Write-Host "${tool}: MISSING  (winget install OpenJS.NodeJS.LTS / winget install Gyan.FFmpeg)" -ForegroundColor Red; $ok = $false }
}
$py = $null
foreach ($c in @("python", "py")) { try { $v = & $c -c "import sys; print(sys.version_info >= (3, 9))" 2>$null; if ($v -eq "True") { $py = $c; break } } catch {} }
if ($py) { Write-Host "python: $py" -ForegroundColor Green } else { Write-Host "python 3.9+: MISSING (winget install Python.Python.3.12)" -ForegroundColor Red; $ok = $false }
$browser = @("C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "C:\Program Files\Microsoft\Edge\Application\msedge.exe", "C:\Program Files\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($browser) { Write-Host "browser: $browser" -ForegroundColor Green } else { Write-Host "browser: no Edge/Chrome found (set R3D_BROWSER)" -ForegroundColor Red; $ok = $false }
if (-not $ok) { Write-Host "Install the missing tools, open a new PowerShell and run this again." -ForegroundColor Yellow; exit 1 }

# 2. render engine packages (three.js, puppeteer-core, Montserrat font) - about 40 MB
Push-Location (Join-Path $skill "engine")
if (-not (Test-Path "node_modules\three\build\three.module.js")) { npm install --no-audit --no-fund }
Pop-Location
Write-Host "engine packages: ok" -ForegroundColor Green

# 3. Python packages: edge-tts (free voice), numpy, sherpa-onnx (word timing)
& $py -m pip install --upgrade --quiet edge-tts numpy sherpa-onnx
if ($LASTEXITCODE -ne 0) { & $py -m pip install --user --quiet edge-tts numpy sherpa-onnx }
& $py -c "import edge_tts, numpy, sherpa_onnx; print('python packages: ok')"

# 4. offline word-timing model (~460 MB, shared with other skills in ~/models)
$models = Join-Path $env:USERPROFILE "models"; $name = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
New-Item -ItemType Directory -Force -Path $models | Out-Null
if (-not (Test-Path (Join-Path $models "$name\encoder.int8.onnx"))) {
  Write-Host "Downloading the word-timing model (~460 MB)..."
  $arc = Join-Path $models "$name.tar.bz2"; $ProgressPreference = "SilentlyContinue"
  Invoke-WebRequest -Uri "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$name.tar.bz2" -OutFile $arc
  tar -xjf $arc -C $models; Remove-Item $arc
}
if (Test-Path (Join-Path $models "$name\encoder.int8.onnx")) { Write-Host "word-timing model: ok" -ForegroundColor Green }
else { Write-Host "word-timing model missing: uploaded voiceovers will be timed by estimate (line cuts ok, single words looser)" -ForegroundColor Yellow }
Write-Host "Setup done." -ForegroundColor Cyan
