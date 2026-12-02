[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$DataDirectory
)

$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'Get-Vaerdata.ps1') -DataDirectory $DataDirectory
