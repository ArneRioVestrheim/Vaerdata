[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$DataDirectory
)

$ErrorActionPreference = 'Stop'

New-Item -Path $DataDirectory -ItemType Directory -Force | Out-Null

$python = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
$pythonArguments = @('-3')
if (-not $python) {
    $python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue
    $pythonArguments = @()
}
if (-not $python) {
    throw 'Python 3 is required to run hent_blindern.py.'
}

$pythonArguments += @(
    (Join-Path $PSScriptRoot 'hent_blindern.py')
    '--contact', 'arne.vestrheim@proton.me'
    '--database', (Join-Path $DataDirectory 'vaerdata.sqlite3')
)
& $python.Source @pythonArguments --product hourly
$hourlyExitCode = $LASTEXITCODE

$now = Get-Date
$day = $now.ToString('yyyy-MM-dd')
$dailyMarker = Join-Path $DataDirectory 'last-daily-run.txt'
if ($now.Hour -ge 6 -and (
    -not (Test-Path -LiteralPath $dailyMarker) -or
    (Get-Content -LiteralPath $dailyMarker -TotalCount 1) -ne $day
)) {
    & $python.Source @pythonArguments --product subseasonal
    if ($LASTEXITCODE -ne 0) {
        throw "Subseasonal collection failed (exit code $LASTEXITCODE)."
    }
    & (Join-Path $PSScriptRoot 'Get-Vaerdata.ps1') -DataDirectory $DataDirectory
    Set-Content -LiteralPath $dailyMarker -Value $day -Encoding ASCII
}

if ($hourlyExitCode -ne 0) {
    throw "Locationforecast collection failed (exit code $hourlyExitCode)."
}
