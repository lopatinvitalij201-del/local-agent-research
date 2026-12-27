param(
    [ValidateSet("4B", "8B", "35B")]
    [string]$Model = "4B",
    [ValidateRange(1024,65535)]
    [int]$Port = 8080
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root ".venv/Scripts/python.exe"
$script = Join-Path $root "07_experiments/local.py"
Write-Host "После сообщения ready откройте http://127.0.0.1:$Port в браузере. Для остановки нажмите Ctrl+C."
& $python $script $Model --serve --port $Port
if ($LASTEXITCODE -ne 0) {throw "Проверьте последний журнал в 08_results"}
