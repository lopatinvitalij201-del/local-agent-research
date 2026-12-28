# Assumes stage 3 has been installed. Verify both local embedding files.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$cache = Join-Path $root "04_models/cache/e5"
$python = Join-Path $root ".venv/Scripts/python.exe"
& $python -m pip install -r (Join-Path $PSScriptRoot "requirements-stage7.txt")
if ($LASTEXITCODE) {throw "pip"}
New-Item -ItemType Directory -Path $cache -Force | Out-Null
foreach ($m in (Get-Content (Join-Path $PSScriptRoot 'assets7.json') -Raw | ConvertFrom-Json)) {
    $dest = Join-Path $cache $m.file
    if (!(Test-Path -LiteralPath $dest)) {
        curl.exe --fail --location --retry 4 --continue-at - --output "$dest.part" $m.url
        if ($LASTEXITCODE) {throw "Download failed for $dest"}
        if ((Get-FileHash -LiteralPath "$dest.part").Hash -ne $m.sha256) {throw "SHA256 $dest.part"}
        Move-Item -LiteralPath "$dest.part" -Destination $dest
    }
    if ((Get-FileHash -LiteralPath $dest).Hash -ne $m.sha256) {throw "SHA256 $dest"}
    Write-Host "OK $dest"
}
