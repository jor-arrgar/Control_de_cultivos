param(
    [ValidateSet('Main', 'Functions', 'Parcels')]
    [string]$Mode
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$functionProject = Join-Path $root 'src\user_data_manager'
$parcelsProject = Join-Path $root 'src\parcels_manager'
$simplifyArchitectureValue = if ([string]::IsNullOrEmpty($env:SIMPLIFY_ARCHITECTURE)) {
    '0'
}
else {
    $env:SIMPLIFY_ARCHITECTURE
}
if ($simplifyArchitectureValue -notmatch '^[+-]?\d+$') {
    throw "SIMPLIFY_ARCHITECTURE must be an integer; got '$simplifyArchitectureValue'."
}
$simplifiedArchitecture = $simplifyArchitectureValue -match '^\+?0*[1-9]\d*$'
$env:SIMPLIFY_ARCHITECTURE = $simplifyArchitectureValue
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

function Test-TcpPort([int]$port) {
    $client = [System.Net.Sockets.TcpClient]::new()
    try {
        $connect = $client.ConnectAsync('127.0.0.1', $port)
        return $connect.Wait(1000) -and $client.Connected
    }
    catch {
        return $false
    }
    finally {
        $client.Dispose()
    }
}

function Test-FastApiHealth([int]$port) {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:$port/health" -TimeoutSec 2
        return $response.StatusCode -eq 200
    }
    catch {
        return $false
    }
}

function Assert-FastApiPortAvailable {
    $port = 8001
    if ($env:FASTAPI_PORT) {
        if ($env:FASTAPI_PORT -notmatch '^\d+$' -or [int]$env:FASTAPI_PORT -lt 1 -or [int]$env:FASTAPI_PORT -gt 65535) {
            throw "FASTAPI_PORT must be a TCP port from 1 to 65535; got '$env:FASTAPI_PORT'."
        }
        $port = [int]$env:FASTAPI_PORT
    }

    if (-not (Test-TcpPort $port) -or (Test-FastApiHealth $port)) {
        return
    }

    Write-Host "Port $port is already accepting connections, but its /health endpoint did not return HTTP 200." -ForegroundColor Yellow
    $listeners = @()
    if (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue) {
        $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    }
    if ($listeners.Count -gt 0) {
        foreach ($listener in $listeners) {
            $processId = $listener.OwningProcess
            $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
            if ($process) {
                Write-Host "Listener: PID $processId ($($process.ProcessName))"
                Write-Host "Confirm this is the stale project process before stopping it:"
                Write-Host "  Stop-Process -Id $processId"
            }
            else {
                Write-Host "Listener PID: $processId"
            }
        }
    }
    else {
        Write-Host "Could not resolve the listener PID. Inspect it with: Get-NetTCPConnection -LocalPort $port -State Listen"
    }
    throw "Free port $port or configure FASTAPI_PORT, then retry the launcher."
}

if ($Mode) {
    if ($Mode -eq 'Main') {
        if (-not $simplifiedArchitecture) {
            Assert-FastApiPortAvailable
        }
        Set-Location $root
        & uv run cultivos
    }
    elseif ($Mode -eq 'Functions') {
        if ($simplifiedArchitecture) {
            Write-Host 'SIMPLIFY_ARCHITECTURE is enabled; skipping Azure Functions.'
            exit 0
        }
        Set-Location $functionProject
        & uv run user-manager
    }
    else {
        if ($simplifiedArchitecture) {
            Write-Host 'SIMPLIFY_ARCHITECTURE is enabled; skipping Parcels Manager Functions.'
            exit 0
        }
        Set-Location $parcelsProject
        & uv run parcels-manager
    }
    exit $LASTEXITCODE
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Install-Uv
}

Ensure-PythonVersion $root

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

if ($simplifiedArchitecture) {
    Write-Host "SIMPLIFY_ARCHITECTURE=${simplifyArchitectureValue}: starting only the Streamlit application."
}
else {
    Ensure-PythonVersion $functionProject
    Ensure-PythonVersion $parcelsProject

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

    Push-Location $parcelsProject
    try {
        & uv sync --locked
        if ($LASTEXITCODE -ne 0) {
            throw 'Failed to sync the Parcels Manager dependencies.'
        }
    }
    finally {
        Pop-Location
    }
}

$scriptPath = $PSCommandPath
$mainArgs = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -Mode Main"
Start-Process powershell.exe -ArgumentList $mainArgs -WorkingDirectory $root
if (-not $simplifiedArchitecture) {
    $functionArgs = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -Mode Functions"
    $parcelsArgs = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -Mode Parcels"
    Start-Process powershell.exe -ArgumentList $functionArgs -WorkingDirectory $functionProject
    Start-Process powershell.exe -ArgumentList $parcelsArgs -WorkingDirectory $parcelsProject
    Write-Host 'Started the application and both Azure Function apps in separate PowerShell windows.'
}
