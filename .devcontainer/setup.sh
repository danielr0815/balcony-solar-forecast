#!/usr/bin/env bash
# The workspace is a bind mount. The default cache in the container's home
# cannot hardlink packages into the project's .venv across that boundary.
set -euo pipefail
time python -m pip install uv
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/.ha-dev/container-uv}"
if [[ -d "$UV_CACHE_DIR" ]]; then
    echo "Existing uv cache directory"
else
    echo "New uv cache directory"
fi
mkdir -p "$UV_CACHE_DIR"
probe=$(mktemp "$UV_CACHE_DIR/link.XXXXXXXX")
link="$PWD/${probe##*/}"
if ln "$probe" "$link" 2>/dev/null; then
    unlink "$link"
    export UV_LINK_MODE="${UV_LINK_MODE:-hardlink}"
    echo "uv cache supports workspace hardlinks. Link mode is $UV_LINK_MODE."
else
    export UV_LINK_MODE=copy
    echo "Workspace hardlinks unavailable. Copying packages."
fi
unlink "$probe"
time uv sync --locked --group dev
