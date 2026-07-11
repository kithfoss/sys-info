#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${HOME}/.local/bin/sys-info"

mkdir -p "$(dirname "$TARGET")"
cp "$SCRIPT_DIR/sys_info.py" "$TARGET"
chmod +x "$TARGET"

echo "Installed: $TARGET"
echo "Run: sys-info"
