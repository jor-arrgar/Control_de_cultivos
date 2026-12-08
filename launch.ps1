param(
    [ValidateSet('Main', 'Functions')]
    [string]$Mode
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$functionProject = Join-Path $root 'src\user_data_manager'
$uvBin = Join-Path $HOME '.local\bin'
if (Test-Path $uvBin) {
    $env:Path = "$uvBin;$env:Path"
}

function Get-RequiredPythonVersion([string]$projectPath) {
    $projectFile = Join-Path $projectPath 'pyproject.toml'
    $content = Get-Content -Raw $projectFile
    if ($content -match '(?m)^requires-python\s*=\s*"[^"]*>=\s*(\d+\.\d+)') {
        return $Matches[1]
    }

    throw "Could not determine the required Python version from $projectFile."
}

function Ensure-PythonVersion([string]$projectPath) {
    $pythonVersion = Get-RequiredPythonVersion $projectPath
    Push-Location $projectPath
    try {
        & uv python find $pythonVersion *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Installing Python $pythonVersion with uv..."
            & uv python install $pythonVersion
            if ($LASTEXITCODE -ne 0) {
                throw "Failed to install Python $pythonVersion."
            }
        }
    }
    finally {
        Pop-Location
    }
}

function Install-Uv {
    $projectFile = Join-Path $root 'pyproject.toml'
    $content = Get-Content -Raw $projectFile
    $uvVersion = $null
    if ($content -match '(?m)^required-version\s*=\s*"==(\d+\.\d+\.\d+)"') {
        $uvVersion = $Matches[1]
    }

    if ($uvVersion) {
        $env:UV_VERSION = $uvVersion
        Write-Host "Installing uv $uvVersion..."
    }
    else {
        Write-Host 'No exact uv CLI version is configured; installing the latest uv...'
    }

    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    if (Test-Path (Join-Path $uvBin 'uv.exe')) {
        $env:Path = "$uvBin;$env:Path"
    }

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw 'uv installation completed, but uv is not available on PATH.'
    }
}

if ($Mode) {
    if ($Mode -eq 'Main') {
        Set-Location $root
        & uv run cultivos
    }
    else {
        Set-Location $functionProject
        & uv run user-manager
    }
    exit $LASTEXITCODE
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Install-Uv
}

Ensure-PythonVersion $root
Ensure-PythonVersion $functionProject

if (-not (Get-Command func -ErrorAction SilentlyContinue)) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw 'Azure Functions Core Tools are missing. Install Node.js/npm, then run this launcher again.'
    }
    Write-Host 'Installing Azure Functions Core Tools v4 with npm...'
    & npm install --global azure-functions-core-tools@4 --unsafe-perm true
    if ($LASTEXITCODE -ne 0) {
        throw 'Failed to install Azure Functions Core Tools.'
    }
    if (-not (Get-Command func -ErrorAction SilentlyContinue)) {
        throw 'Azure Functions Core Tools installed, but func is not available on PATH.'
    }
}

Push-Location $root
try {
    & uv sync --locked
    if ($LASTEXITCODE -ne 0) {
        throw 'Failed to sync the main project dependencies.'
    }
}
finally {
    Pop-Location
}

Push-Location $functionProject
try {
    & uv sync --locked
    if ($LASTEXITCODE -ne 0) {
        throw 'Failed to sync the Function project dependencies.'
    }
}
finally {
    Pop-Location
}

$scriptPath = $PSCommandPath
$mainArgs = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -Mode Main"
$functionArgs = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -Mode Functions"
Start-Process powershell.exe -ArgumentList $mainArgs -WorkingDirectory $root
Start-Process powershell.exe -ArgumentList $functionArgs -WorkingDirectory $functionProject
Write-Host 'Started the application and Azure Function in separate PowerShell windows.'
