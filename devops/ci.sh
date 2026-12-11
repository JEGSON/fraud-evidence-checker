#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"

if [[ $# != 2 ]]; then
    printf 'Usage: bash devops/ci.sh SOURCE_DIRECTORY IMAGE_TAG\n' >&2
    exit 2
fi
source_dir=$(cd -- "$1" && pwd)
image_tag=$2
container_id=

cleanup() {
    if [[ -n $container_id ]]; then
        docker rm -f "$container_id" >/dev/null || true
    fi
}
trap cleanup EXIT

smoke() {
    local image=$1 published url i
    container_id=$(docker run -d --publish 127.0.0.1::8080 "$image") || return 1
    [[ $(docker inspect --format '{{.Image}}' "$container_id") == "$image" ]] || return 1
    published=$(docker port "$container_id" 8080/tcp) || return 1
    url=http://$published
    printf 'Smoke testing exact image %s at %s\n' "$image" "$url"
    for ((i=0; i<80; i++)); do
        if "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url "$url" --only health >/dev/null 2>&1; then
            "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url "$url"
            return $?
        fi
        sleep 0.25
    done
    printf 'Image did not become ready for smoke checks.\n' >&2
    docker logs --tail 15 "$container_id" >&2 || true
    return 1
}

if ! timed ci.contract "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --source "$source_dir"; then
    printf 'PROMOTION BLOCKED: source contract failed before the image build.\n'
    exit 1
fi
timed ci.compose-source docker compose -f "$source_dir/compose.yaml" config --quiet
timed ci.compose-staging env RELEASE_IMAGE="$image_tag" STAGING_PORT=18081 \
    docker compose -f "$DEVOPS_DIR/compose.staging.yaml" config --quiet
timed ci.build docker build --progress plain --tag "$image_tag" "$source_dir"
built_id=$(image_id "$image_tag")
printf 'Built release %s with image ID %s\n' "$image_tag" "$built_id"
timed ci.smoke smoke "$built_id"
printf 'RELEASE CHECKS PASSED: %s %s\n' "$image_tag" "$built_id"
if [[ -n ${GITHUB_OUTPUT:-} ]]; then
    printf 'image_id=%s\n' "$built_id" >> "$GITHUB_OUTPUT"
fi
