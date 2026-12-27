# Run from PowerShell 7. Download only missing project files and verify before extraction.
param([switch]$IncludeMoE)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$bin = Join-Path $PSScriptRoot 'runtime/bin'
$cache = Join-Path $root '04_models/cache'
$venv = Join-Path $root '.venv'
$py = Join-Path $venv 'Scripts/python.exe'
if (!(Test-Path $py)) {
    python -m venv $venv
    if ($LASTEXITCODE) {throw 'venv'}
}
& $py -m pip install -r (Join-Path $PSScriptRoot 'requirements-stage3.txt')
if ($LASTEXITCODE) {throw 'pip'}
New-Item -ItemType Directory -Path $bin,$cache -Force | Out-Null
foreach ($m in (Get-Content (Join-Path $PSScriptRoot 'assets.json') -Raw | ConvertFrom-Json)) {
    if (!$IncludeMoE -and $m.file -match '35B') {continue}
    $zip = $m.file.EndsWith('.zip')
    $folder = if ($zip) {Split-Path $bin -Parent} else {$cache}
    $path = Join-Path $folder $m.file
    if (!(Test-Path -LiteralPath $path)) {
        curl.exe --fail --location --retry 4 --continue-at - --output "$path.part" $m.url
        if ($LASTEXITCODE) {throw "Download failed for $path"}
        if ((Get-FileHash -LiteralPath "$path.part").Hash -ne $m.sha256) {throw "SHA256 $path.part"}
        Move-Item -LiteralPath "$path.part" -Destination $path
    }
    if ((Get-FileHash -LiteralPath $path).Hash -ne $m.sha256) {throw "SHA256 $path"}
    if ($zip) {[IO.Compression.ZipFile]::ExtractToDirectory($path,$bin,$true)}
    Write-Host "OK $path"
}
