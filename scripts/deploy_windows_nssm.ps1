param(
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [string]$PythonExe = "python",
    [string]$NssmExe = "nssm",
    [string]$ServiceName = "SubForge",
    [string]$BindHost = "0.0.0.0",
    [int]$Port = 5055,
    [string]$FfmpegDir = ""
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $InstallDir)) {
    throw "InstallDir not found: $InstallDir"
}

$VenvDir = Join-Path $InstallDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$LogDir = Join-Path $InstallDir "logs"
$DataDir = Join-Path $InstallDir "data"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null

if (-not (Test-Path -LiteralPath $VenvPython)) {
    & $PythonExe -m venv $VenvDir
}

& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $InstallDir "requirements.txt")

$Existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if (-not $Existing) {
    & $NssmExe install $ServiceName $VenvPython "app.py --serve"
} else {
    & $NssmExe stop $ServiceName | Out-Null
    & $NssmExe set $ServiceName Application $VenvPython
    & $NssmExe set $ServiceName AppParameters "app.py --serve"
}

& $NssmExe set $ServiceName AppDirectory $InstallDir
& $NssmExe set $ServiceName Start SERVICE_AUTO_START
& $NssmExe set $ServiceName AppStdout (Join-Path $LogDir "service.out.log")
& $NssmExe set $ServiceName AppStderr (Join-Path $LogDir "service.err.log")
& $NssmExe set $ServiceName AppRotateFiles 1
& $NssmExe set $ServiceName AppRotateBytes 5242880

$EnvLines = @(
    "PYTHONUNBUFFERED=1",
    "HOST=$BindHost",
    "PORT=$Port",
    "USE_WAITRESS=1",
    "SUBFORGE_DATA_DIR=$DataDir"
)
if ($FfmpegDir -ne "") {
    $EnvLines += "FFMPEG_DIR=$FfmpegDir"
    $EnvLines += "PATH=$FfmpegDir;C:\Windows\System32;C:\Windows"
}
& $NssmExe set $ServiceName AppEnvironmentExtra @EnvLines

& $NssmExe start $ServiceName
Write-Output "Service '$ServiceName' configured and started on ${BindHost}:${Port}"
