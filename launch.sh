#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
FUNCTION_PROJECT="$ROOT/src/user_data_manager"
SCRIPT="$ROOT/launch.sh"
export PATH="$HOME/.local/bin:$PATH"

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

open_shell() {
    local title="$1"
    local mode="$2"
    local command='"$1" "$2"; exec bash'

    if command -v gnome-terminal >/dev/null 2>&1; then
        gnome-terminal --title="$title" -- bash -lc "$command" _ "$SCRIPT" "$mode" >/dev/null 2>&1 &
    elif command -v konsole >/dev/null 2>&1; then
        konsole --new-tab -p "tabtitle=$title" -e bash -lc "$command" _ "$SCRIPT" "$mode" >/dev/null 2>&1 &
    elif command -v x-terminal-emulator >/dev/null 2>&1; then
        x-terminal-emulator -T "$title" -e bash -lc "$command" _ "$SCRIPT" "$mode" >/dev/null 2>&1 &
    elif command -v xterm >/dev/null 2>&1; then
        xterm -T "$title" -e bash -lc "$command" _ "$SCRIPT" "$mode" >/dev/null 2>&1 &
    else
        mkdir -p "$ROOT/logs"
        nohup bash "$SCRIPT" "$mode" >"$ROOT/logs/$mode.log" 2>&1 </dev/null &
        echo "No terminal emulator found; $title is running in the background. Output: logs/$mode.log"
    fi
}

if [[ "${1:-}" == "main" ]]; then
    cd "$ROOT"
    exec uv run cultivos
elif [[ "${1:-}" == "functions" ]]; then
    cd "$FUNCTION_PROJECT"
    exec uv run user-manager
elif [[ $# -ne 0 ]]; then
    echo "Usage: $0 [main|functions]" >&2
    exit 2
fi

if ! command -v uv >/dev/null 2>&1; then
    install_uv
fi

ensure_python_version "$ROOT"
ensure_python_version "$FUNCTION_PROJECT"
install_functions_core_tools
sync_project "$ROOT"
sync_project "$FUNCTION_PROJECT"

open_shell "Control de Cultivos" main
open_shell "Azure Functions" functions
echo "Started the application and Azure Function in separate shells."
