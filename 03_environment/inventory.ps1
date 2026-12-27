# PowerShell 7. Read-only inventory, JSON on stdout. No serials or user paths.
$ErrorActionPreference='Stop'
$os=Get-CimInstance Win32_OperatingSystem
$pc=Get-CimInstance Win32_ComputerSystem
$cpu=Get-CimInstance Win32_Processor
$modules=Get-CimInstance Win32_PhysicalMemory
$gpu=nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free,temperature.gpu --format=csv,noheader,nounits | ConvertFrom-Csv -Header model,driver,totalMiB,freeMiB,tempC
if ($LASTEXITCODE -ne 0) {throw 'nvidia-smi failed'}
$packages=python -c "import importlib.metadata as m,json; p={x.metadata['Name'].lower():x.version for x in m.distributions() if x.metadata['Name']};print(json.dumps({n:p.get(n) for n in 'numpy pandas scipy psutil openpyxl python-docx pymupdf jupyterlab pytest fastapi pydantic faiss-cpu nvidia-ml-py llama-cpp-python torch'.split()}))" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) {throw 'python failed'}
[ordered]@{
 time=Get-Date -Format o
 machine="$($pc.Manufacturer) $($pc.Model)"
 os="$($os.Caption) $($os.BuildNumber)"
 cpu=$cpu.Name
 cores=$cpu.NumberOfCores
 logical=$cpu.NumberOfLogicalProcessors
 installedGiB=($modules | Measure-Object Capacity -Sum).Sum/1GB
 visibleGiB=[math]::Round($os.TotalVisibleMemorySize/1MB,2)
 availableGiB=[math]::Round($os.FreePhysicalMemory/1MB,2)
 pagefileMiB=@(Get-CimInstance Win32_PageFileUsage | Select-Object AllocatedBaseSize,CurrentUsage)
 gpu=$gpu
 diskFreeGiB=@(Get-PSDrive -Name C,D | Select-Object Name,@{n='GiB';e={[math]::Round($_.Free/1GB,2)}})
 power=powercfg /getactivescheme
 git=git --version
 python=python -V
 packages=$packages
 missingFromPath=@('llama-server','llama-cli','ollama','nvcc','conda','jupyter' | Where-Object {!(Get-Command $_ -ErrorAction SilentlyContinue)})
} | ConvertTo-Json -Depth 5
