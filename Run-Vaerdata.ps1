[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$DataDirectory
)

$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'Get-Vaerdata.ps1') -DataDirectory $DataDirectory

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
& $python.Source @pythonArguments
if ($LASTEXITCODE -ne 0) {
    throw "hent_blindern.py failed (exit code $LASTEXITCODE)."
}
