[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$DataDirectory
)

$ErrorActionPreference = 'Stop'
$url = 'https://api.met.no/weatherapi/subseasonal/1.0/complete?lat=59.9333&lon=10.7166'
$userAgent = 'Vaerdata/0.1 (https://github.com/ArneRioVestrheim/Vaerdata; arne.vestrheim@proton.me)'

$response = Invoke-WebRequest -UseBasicParsing -Uri $url -UserAgent $userAgent -TimeoutSec 60
$forecast = $response.Content | ConvertFrom-Json
if (-not $forecast.properties) {
    throw 'MET returned an unexpected forecast format.'
}

$directory = [System.IO.Directory]::CreateDirectory($DataDirectory)
$timestamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ')
$path = Join-Path $directory.FullName "oslo-$timestamp.json"
$tempPath = Join-Path $directory.FullName ([Guid]::NewGuid().ToString() + '.tmp')

try {
    [System.IO.File]::WriteAllText($tempPath, $response.Content)
    [System.IO.File]::Move($tempPath, $path)
} finally {
    [System.IO.File]::Delete($tempPath)
}

Write-Output "Saved $path"
