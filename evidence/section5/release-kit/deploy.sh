#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"

if [[ $# != 3 ]]; then
    printf 'Usage: bash devops/deploy.sh STAGING_PROJECT HOST_PORT RELEASE_IMAGE\n' >&2
    exit 2
fi
project=$1
STAGING_PORT=$2
RELEASE_IMAGE=$3
export STAGING_PORT RELEASE_IMAGE

if ! [[ $project =~ ^fraud-evidence-section5(-[a-z0-9]+)*$ &&
        $STAGING_PORT =~ ^[1-9][0-9]{0,4}$ ]] ||
        (( STAGING_PORT > 65535 || STAGING_PORT == 18080 )); then
    printf 'Use a fraud-evidence-section5 project and a localhost port other than 18080.\n' >&2
    exit 2
fi

lock=$DEVOPS_DIR/.work/deploy-$project.lock
mkdir -p -- "$DEVOPS_DIR/.work"
if ! mkdir -- "$lock"; then
    printf 'Another deployment holds the lock for %s.\n' "$project" >&2
    exit 2
fi
trap 'rmdir -- "$lock"' EXIT

compose() {
    docker compose --project-name "$project" --file "$DEVOPS_DIR/compose.staging.yaml" "$@"
}

verify_release() {
    local expected=$1 current running
    current=$(compose ps -q worker) || return 1
    [[ -n $current ]] || return 1
    running=$(docker inspect --format '{{.Image}}' "$current") || return 1
    printf 'Running image ID: %s\n' "$running"
    if [[ $running != "$expected" ]]; then
        printf 'FAIL image identity: expected %s\n' "$expected" >&2
        return 1
    fi
    "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url "http://127.0.0.1:$STAGING_PORT"
}

start_release() {
    compose up --detach --wait --wait-timeout 30 --no-build --pull never worker
}

candidate_id=$(image_id "$RELEASE_IMAGE")
previous_id=
previous_ref=
previous_container=$(compose ps --all --quiet worker)
if [[ -n $previous_container ]]; then
    previous_id=$(docker inspect --format '{{.Image}}' "$previous_container")
    previous_ref=$(docker inspect --format '{{.Config.Image}}' "$previous_container")
    if [[ $(docker port "$previous_container" 8080/tcp) != "127.0.0.1:$STAGING_PORT" ]] ||
            ! timed staging.verify-previous verify_release "$previous_id"; then
        printf 'Existing staging worker could not be recorded as known-good. Deployment aborted.\n' >&2
        exit 2
    fi
    printf 'Recorded known-good release: %s %s\n' "$previous_ref" "$previous_id"
else
    printf 'First deployment: no prior release exists for rollback.\n'
fi

printf 'Deploying %s %s to %s at 127.0.0.1:%s\n' "$RELEASE_IMAGE" "$candidate_id" "$project" "$STAGING_PORT"
if timed staging.start start_release &&
        timed staging.verify-candidate verify_release "$candidate_id"; then
    printf 'STAGING VERIFIED: %s %s\n' "$RELEASE_IMAGE" "$candidate_id"
    exit 0
fi

printf 'STAGING REJECTED: %s %s\n' "$RELEASE_IMAGE" "$candidate_id"
printf 'Rejected worker log excerpt:\n'
compose logs --no-color --tail 15 worker || true
if [[ -z $previous_id ]]; then
    printf 'No previous release to restore. Stopping the failed staging worker.\n' >&2
    compose stop worker || true
    exit 1
fi

RELEASE_IMAGE=$previous_ref
if [[ $(image_id "$RELEASE_IMAGE" 2>/dev/null || true) != "$previous_id" ]]; then
    RELEASE_IMAGE="fraud-evidence-checker:rollback-${previous_id#sha256:}"
    docker tag "$previous_id" "$RELEASE_IMAGE"
fi
printf 'Restoring recorded image: %s %s\n' "$RELEASE_IMAGE" "$previous_id"
if timed rollback.start start_release &&
        timed rollback.verify verify_release "$previous_id"; then
    printf 'ROLLBACK VERIFIED: %s %s\n' "$RELEASE_IMAGE" "$previous_id"
    exit 1
fi
printf 'ROLLBACK FAILED: verification did not pass.\n' >&2
exit 2
