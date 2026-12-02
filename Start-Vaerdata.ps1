[CmdletBinding()]
param(
    [switch]$Install
)

$ErrorActionPreference = 'Stop'
$repositoryUrl = 'https://github.com/ArneRioVestrheim/Vaerdata.git'
$root = Join-Path $env:LOCALAPPDATA 'Vaerdata'
$checkout = Join-Path $root 'repo'
$dataDirectory = Join-Path $root 'data'

if ($Install) {
    $git = (Get-Command git.exe -CommandType Application).Source
    New-Item -ItemType Directory -Path $root -Force | Out-Null
    $launcher = Join-Path $root 'Start-Vaerdata.ps1'
    if ($PSCommandPath -ne $launcher) {
        Copy-Item -LiteralPath $PSCommandPath -Destination $launcher -Force
    }
    Set-Content -LiteralPath (Join-Path $root 'git-path.txt') -Value $git -Encoding UTF8

    $powerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $action = New-ScheduledTaskAction -Execute $powerShell -Argument (
        '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "{0}"' -f $launcher
    )
    $trigger = New-ScheduledTaskTrigger -Daily -At '06:00'
    $repeating = New-ScheduledTaskTrigger -Once -At '06:00' -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 1)
    $trigger.Repetition = $repeating.Repetition
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
    $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive
    Register-ScheduledTask -TaskName 'Vaerdata' -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
    Start-ScheduledTask -TaskName 'Vaerdata'
    return
}

Start-Transcript -Path (Join-Path $root 'Vaerdata.log') -Append | Out-Null
try {
    $git = Get-Content -LiteralPath (Join-Path $root 'git-path.txt') -TotalCount 1
    $env:GIT_TERMINAL_PROMPT = '0'
    if (Test-Path -LiteralPath (Join-Path $checkout '.git')) {
        $branch = & $git -C $checkout branch --show-current
        if ($LASTEXITCODE -ne 0 -or $branch -cne 'main') {
            throw 'The Vaerdata checkout must be on main.'
        }
        $changes = & $git -C $checkout status --porcelain
        if ($LASTEXITCODE -ne 0 -or $changes) {
            throw 'The Vaerdata checkout must be clean.'
        }
        & $git -C $checkout pull --ff-only $repositoryUrl main
    } else {
        & $git clone --branch main --single-branch $repositoryUrl $checkout
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Git synchronization failed (exit code $LASTEXITCODE)."
    }

    & (Join-Path $checkout 'Run-Vaerdata.ps1') -DataDirectory $dataDirectory
} finally {
    Stop-Transcript | Out-Null
}
