param(
    [string]$HostName = '127.0.0.1',
    [int]$Port = 8000,
    [switch]$NoReload
)

$ErrorActionPreference = 'Stop'
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    $projectPython = (Get-Command python -CommandType Application -ErrorAction Stop).Source
}

$uvicornArgs = @('-m', 'uvicorn', 'main:app', '--host', $HostName, '--port', "$Port", '--no-access-log')
if (-not $NoReload) {
    $uvicornArgs += '--reload'
}

Push-Location -LiteralPath $PSScriptRoot
try {
    & $projectPython @uvicornArgs
    $uvicornExitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $uvicornExitCode
