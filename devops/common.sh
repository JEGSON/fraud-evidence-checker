#!/usr/bin/env bash
# Shared paths and wall-clock measurements for local and hosted checks.
DEVOPS_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_DIR=$(dirname -- "$DEVOPS_DIR")
PYTHON_BIN=${PYTHON_BIN:-python3}
export PYTHONDONTWRITEBYTECODE=1

monotonic_ms() {
    "$PYTHON_BIN" -c 'from time import monotonic_ns; print(monotonic_ns() // 1_000_000)'
}

timed() {
    local label=$1 started finished status
    shift
    started=$(monotonic_ms) || return 1
    if "$@"; then status=0; else status=$?; fi
    finished=$(monotonic_ms) || return 1
    printf 'TIMING %s %s ms (exit %s)\n' "$label" "$((finished - started))" "$status"
    return "$status"
}

image_id() {
    docker image inspect --format '{{.Id}}' "$1"
}
