param(
    [string]$HostName = '127.0.0.1',
    [int]$Port = 4000,
    [string]$User = 'root',
    [string]$Password,
    [string]$Database = 'library',
    [switch]$Reset
)

$ErrorActionPreference = 'Stop'
$projectPython = Join-Path $PSScriptRoot '..\..\backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    $projectPython = (Get-Command python -CommandType Application -ErrorAction Stop).Source
}

$initScript = Join-Path $PSScriptRoot 'init.py'
$arguments = @('-X', 'utf8', $initScript, '--host', $HostName, '--port', "$Port", '--user', $User, '--database', $Database)
if ($Reset) {
    $arguments += '--reset'
}

$previousPassword = $env:DDBS_INIT_PASSWORD
try {
    if ($PSBoundParameters.ContainsKey('Password')) {
        $env:DDBS_INIT_PASSWORD = $Password
    }
    & $projectPython @arguments
    $initExitCode = $LASTEXITCODE
} finally {
    $env:DDBS_INIT_PASSWORD = $previousPassword
}
exit $initExitCode
