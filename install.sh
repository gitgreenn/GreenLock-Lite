#!/usr/bin/env bash
set -euo pipefail

# Green Lock Lite - Universal Cross-Platform Installer (macOS & Linux)
echo "=================================================="
echo "  Green Lock Lite - Auto-Detecting Installer"
echo "=================================================="

OS="$(uname -s)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "$OS" == "Darwin" ]]; then
    echo "Detected OS: macOS"
    if ! command -v python3 >/dev/null 2>&1; then
        echo "Python 3 not found. Installing via Homebrew..."
        if command -v brew >/dev/null 2>&1; then
            brew install python python-tk
        else
            echo "Please install Python 3 from https://www.python.org/ or install Homebrew first."
            exit 1
        fi
    fi
elif [[ "$OS" == "Linux" ]]; then
    echo "Detected OS: Linux"
    if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "import tkinter" 2>/dev/null; then
        echo "Installing Python 3 & Tkinter..."
        if command -v apt-get >/dev/null 2>&1; then
            sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-tk
        elif command -v dnf >/dev/null 2>&1; then
            sudo dnf install -y python3 python3-tkinter
        elif command -v pacman >/dev/null 2>&1; then
            sudo pacman -Sy --noconfirm python tk
        else
            echo "Please install python3, python3-venv, and python3-tk using your package manager."
            exit 1
        fi
    fi
else
    echo "Unsupported shell OS: $OS (Use GreenLockLiteSetup.exe on Windows)"
    exit 1
fi

python3 "$SCRIPT_DIR/installer.py" --silent
echo ""
echo "=================================================="
echo "  Done! Right-click any file or folder to use."
echo "=================================================="
