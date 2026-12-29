#!/usr/bin/env bash
# A single 'up' builds the dev image, starts the container and runs postCreate.
# Only restored BuildKit layers can be reused. No test results or .venv.
set -euo pipefail
cache="${RUNNER_TEMP:?}/bsf-layers"
args=()
if [[ ${SMOKE:-} == true && ${CACHE_HIT:-} == true && -s "$cache/index.json" ]]; then
    echo "Devcontainer layers restored"
    args+=(--cache-from "type=local,src=$cache")
elif [[ ${EXPORT_LAYERS:-} == true && ${CACHE_HIT:-} != true ]]; then
    echo "Fresh devcontainer build with layer export"
    args+=(--cache-to "type=local,mode=min,dest=$cache,ignore-error=true")
else
    echo "Fresh devcontainer build"
fi
time devcontainer up --workspace-folder "$PWD" --mount-workspace-git-root false --frozen-lockfile "${args[@]}"
