#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
FUNCTION_PROJECT="$ROOT/src/user_data_manager"
PARCELS_PROJECT="$ROOT/src/parcels_manager"
SCRIPT="$ROOT/launch.sh"
export PATH="$HOME/.local/bin:$PATH"

SIMPLIFY_ARCHITECTURE_VALUE="${SIMPLIFY_ARCHITECTURE:-0}"
if [[ ! "$SIMPLIFY_ARCHITECTURE_VALUE" =~ ^[+-]?[0-9]+$ ]]; then
    echo "SIMPLIFY_ARCHITECTURE must be an integer; got '$SIMPLIFY_ARCHITECTURE_VALUE'." >&2
    exit 2
fi
if [[ "$SIMPLIFY_ARCHITECTURE_VALUE" =~ ^\+?0*[1-9][0-9]*$ ]]; then
    SIMPLIFIED_ARCHITECTURE=1
else
    SIMPLIFIED_ARCHITECTURE=0
fi
export SIMPLIFY_ARCHITECTURE="$SIMPLIFY_ARCHITECTURE_VALUE"

required_python_version() {
    local project_file="$1/pyproject.toml"
    local version
    version="$(sed -nE 's/^[[:space:]]*requires-python[[:space:]]*=[[:space:]]*"[^"]*>=[[:space:]]*([0-9]+\.[0-9]+).*/\1/p' "$project_file" | head -n 1)"
    if [[ -z "$version" ]]; then
        echo "Could not determine the required Python version from $project_file." >&2
        exit 1
    fi
    printf '%s\n' "$version"
}

install_uv() {
    local uv_version=""
    uv_version="$(sed -nE 's/^[[:space:]]*required-version[[:space:]]*=[[:space:]]*"==([0-9]+\.[0-9]+\.[0-9]+)".*/\1/p' "$ROOT/pyproject.toml" | head -n 1)"

    if [[ -n "$uv_version" ]]; then
        echo "Installing uv $uv_version..."
        UV_VERSION="$uv_version" sh -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
    else
        echo "No exact uv CLI version is configured; installing the latest uv..."
        curl -LsSf https://astral.sh/uv/install.sh | sh
    fi

    export PATH="$HOME/.local/bin:$PATH"
    if ! command -v uv >/dev/null 2>&1; then
        echo "uv installation completed, but uv is not available on PATH." >&2
        exit 1
    fi
}

ensure_python_version() {
    local project_path="$1"
    local version
    version="$(required_python_version "$project_path")"

    if ! (cd "$project_path" && uv python find "$version" >/dev/null 2>&1); then
        echo "Installing Python $version with uv..."
        uv python install "$version"
    fi
}

install_functions_core_tools() {
    if command -v func >/dev/null 2>&1; then
        return
    fi
    if ! command -v npm >/dev/null 2>&1; then
        echo "Azure Functions Core Tools are missing. Install Node.js/npm, then run this launcher again." >&2
        exit 1
    fi

    echo "Installing Azure Functions Core Tools v4 with npm..."
    npm install --global azure-functions-core-tools@4 --unsafe-perm true
    if ! command -v func >/dev/null 2>&1; then
        echo "Azure Functions Core Tools installed, but func is not available on PATH." >&2
        exit 1
    fi
}

sync_project() {
    local project_path="$1"
    (cd "$project_path" && uv sync --locked)
}

check_fastapi_port() {
    local port="${FASTAPI_PORT:-8001}"
    local status

    if [[ ! "$port" =~ ^[0-9]+$ ]] || ((port < 1 || port > 65535)); then
        echo "FASTAPI_PORT must be a TCP port from 1 to 65535; got '$port'." >&2
        return 1
    fi

    status="$(curl --silent --output /dev/null --write-out '%{http_code}' \
        --max-time 2 "http://127.0.0.1:$port/health" 2>/dev/null)" || status="000"
    if [[ "$status" == "200" ]]; then
        return 0
    fi

    if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
        echo "Port $port is already accepting connections, but its /health endpoint did not return HTTP 200." >&2
        if command -v lsof >/dev/null 2>&1; then
            lsof -nP -iTCP:"$port" -sTCP:LISTEN >&2 || true
        elif command -v fuser >/dev/null 2>&1; then
            local pids
            pids="$(fuser -n tcp "$port" 2>/dev/null || true)"
            for pid in $pids; do
                ps -p "$pid" -o pid=,ppid=,args= >&2
            done
        elif command -v ss >/dev/null 2>&1; then
            ss -ltnp "sport = :$port" >&2 || true
        else
            pgrep -af 'uvicorn|control_de_cultivos\.api' >&2 || true
            echo "Install lsof or psmisc to identify the port owner (for example: sudo apt install lsof)." >&2
        fi
        echo "Stop only the confirmed project process, then retry. On Linux: kill -TERM <PID>." >&2
        echo "If permission is denied, use sudo kill -TERM <PID>." >&2
        return 1
    fi
}


# ============================================================
# TERMINAL PERSONALIZATION
# ============================================================

set_terminal_identity() {
    local title="$1"
    local background="$2"
    local foreground="$3"

    # Set terminal window title
    printf '\033]0;%s\007' "$title"

    # Set terminal background and foreground colors
    printf '\033]11;%s\007' "$background"
    printf '\033]10;%s\007' "$foreground"

    # Display startup header
    clear
    printf '\n'
    printf '  ╔══════════════════════════════════════════════╗\n'
    printf '  ║  %-44s║\n' "$title"
    printf '  ╚══════════════════════════════════════════════╝\n'
    printf '\n'
}


# ============================================================
# PROCESS TERMINAL CONFIGURATION
# ============================================================

get_terminal_theme() {
    case "$1" in
        main)
            TERMINAL_TITLE="🌱 Control de Cultivos"
            TERMINAL_BACKGROUND="#183526"
            TERMINAL_FOREGROUND="#d5f5df"
            ;;
        functions)
            TERMINAL_TITLE="👤 Users Manager"
            TERMINAL_BACKGROUND="#172B45"
            TERMINAL_FOREGROUND="#d6e8ff"
            ;;
        parcels)
            TERMINAL_TITLE="📦 Parcels Manager"
            TERMINAL_BACKGROUND="#382344"
            TERMINAL_FOREGROUND="#f0ddff"
            ;;
        *)
            TERMINAL_TITLE="Project Terminal"
            TERMINAL_BACKGROUND="#1e1e2e"
            TERMINAL_FOREGROUND="#cdd6f4"
            ;;
    esac
}


# ============================================================
# OPEN TERMINAL
# ============================================================

open_shell() {
    local title="$1"
    local mode="$2"

    get_terminal_theme "$mode"

    local -a terminal_command=(
        bash -lc
        '"$4" "$5"; status=$?; printf "\nProcess exited with status %s. Interactive shell remains open.\n" "$status"; exec bash -i'
        _
        "$TERMINAL_TITLE"
        "$TERMINAL_BACKGROUND"
        "$TERMINAL_FOREGROUND"
        "$SCRIPT"
        "$mode"
    )

    if command -v gnome-terminal >/dev/null 2>&1; then
        gnome-terminal \
            --title="$TERMINAL_TITLE" \
            -- bash "${terminal_command[@]:1}" \
            >/dev/null 2>&1 &

    elif command -v konsole >/dev/null 2>&1; then
        konsole \
            --new-tab \
            -p "tabtitle=$TERMINAL_TITLE" \
            -e bash "${terminal_command[@]:1}" \
            >/dev/null 2>&1 &

    elif command -v x-terminal-emulator >/dev/null 2>&1; then
        x-terminal-emulator \
            -T "$TERMINAL_TITLE" \
            -e bash "${terminal_command[@]:1}" \
            >/dev/null 2>&1 &

    elif command -v xterm >/dev/null 2>&1; then
        xterm \
            -T "$TERMINAL_TITLE" \
            -e bash "${terminal_command[@]:1}" \
            >/dev/null 2>&1 &

    else
        mkdir -p "$ROOT/logs"

        nohup bash "$SCRIPT" "$mode" \
            >"$ROOT/logs/$mode.log" \
            2>&1 </dev/null &

        echo "No terminal emulator found; $title is running in the background."
        echo "Output: logs/$mode.log"
    fi
}


# ============================================================
# PROCESS ENTRY POINTS
# ============================================================

if [[ "${1:-}" == "main" ]]; then

    get_terminal_theme main
    set_terminal_identity \
        "$TERMINAL_TITLE" \
        "$TERMINAL_BACKGROUND" \
        "$TERMINAL_FOREGROUND"

    cd "$ROOT"

    if ((SIMPLIFIED_ARCHITECTURE == 0)); then
        check_fastapi_port
    fi

    exec uv run cultivos

elif [[ "${1:-}" == "functions" ]]; then

    if ((SIMPLIFIED_ARCHITECTURE > 0)); then
        echo "SIMPLIFY_ARCHITECTURE is enabled; skipping Azure Functions."
        exit 0
    fi

    get_terminal_theme functions
    set_terminal_identity \
        "$TERMINAL_TITLE" \
        "$TERMINAL_BACKGROUND" \
        "$TERMINAL_FOREGROUND"

    cd "$FUNCTION_PROJECT"

    exec uv run user-manager

elif [[ "${1:-}" == "parcels" ]]; then

    if ((SIMPLIFIED_ARCHITECTURE > 0)); then
        echo "SIMPLIFY_ARCHITECTURE is enabled; skipping Parcels Manager."
        exit 0
    fi

    get_terminal_theme parcels
    set_terminal_identity \
        "$TERMINAL_TITLE" \
        "$TERMINAL_BACKGROUND" \
        "$TERMINAL_FOREGROUND"

    cd "$PARCELS_PROJECT"

    exec uv run parcels-manager

elif [[ $# -ne 0 ]]; then

    echo "Usage: $0 [main|functions|parcels]" >&2
    exit 2
fi


# ============================================================
# PROJECT INITIALIZATION
# ============================================================

if ! command -v uv >/dev/null 2>&1; then
    install_uv
fi

ensure_python_version "$ROOT"
sync_project "$ROOT"


# ============================================================
# LAUNCH PROCESSES
# ============================================================

if ((SIMPLIFIED_ARCHITECTURE > 0)); then

    open_shell "Control de Cultivos" main

    echo "SIMPLIFY_ARCHITECTURE=$SIMPLIFIED_ARCHITECTURE_VALUE: started only the Streamlit application."

else

    ensure_python_version "$FUNCTION_PROJECT"
    ensure_python_version "$PARCELS_PROJECT"

    install_functions_core_tools

    sync_project "$FUNCTION_PROJECT"
    sync_project "$PARCELS_PROJECT"

    open_shell "Control de Cultivos" main
    open_shell "Azure Functions" functions
    open_shell "Parcels Manager" parcels

    echo "Started the application and both Azure Function apps in separate shells."

fi
