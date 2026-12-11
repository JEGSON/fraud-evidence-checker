#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
unset APP_ENV

port=${1:-18081}
if ! [[ $port =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 || port == 18080 )); then
    printf 'Choose a localhost staging port different from 18080.\n' >&2
    exit 2
fi
"$PYTHON_BIN" - "$port" <<'PY'
import socket
import sys

with socket.socket() as probe:
    probe.bind(("127.0.0.1", int(sys.argv[1])))
PY

run=$(date -u +%Y%m%d%H%M%S)
project=fraud-evidence-section5-$run
good_tag=${VERIFIED_IMAGE_TAG:-fraud-evidence-checker:section5-good-$run}
blocked_tag=fraud-evidence-checker:section5-blocked-$run
candidate_tag=fraud-evidence-checker:section5-stage-fault-$run
url=http://127.0.0.1:$port
evidence_dir=evidence/section5/run-$run
out=$PROJECT_DIR/$evidence_dir
mkdir -- "$out"
if [[ -n ${GITHUB_OUTPUT:-} ]]; then
    printf 'evidence_dir=%s\n' "$evidence_dir" >> "$GITHUB_OUTPUT"
    unset GITHUB_OUTPUT
fi
mkdir -p -- "$DEVOPS_DIR/.work"
work=$(mktemp -d "$DEVOPS_DIR/.work/demo.XXXXXXXX")
monitor_pid=
cleanup() {
    if [[ -n $monitor_pid ]]; then
        touch "$work/done"
        wait "$monitor_pid" || true
    fi
    rm -rf -- "$work"
}
trap cleanup EXIT
exec > >(tee "$out/terminal-transcript.txt") 2>&1

staging() {
    env RELEASE_IMAGE="$good_tag" STAGING_PORT="$port" \
        docker compose --project-name "$project" --file "$DEVOPS_DIR/compose.staging.yaml" "$@"
}
original() {
    docker compose --project-name fraud-evidence-checker --file "$PROJECT_DIR/compose.yaml" "$@"
}
identity() {
    docker inspect --format '{{.Id}} {{.Image}}' "$1"
}

run_label='Local staging demonstration'
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    run_label='GitHub Actions staging demonstration'
fi
printf '%s | COM7333 Section 5\n' "$run_label"
printf 'Run started: %s UTC | staging project: %s | host port: %s\n' \
    "$(date -u '+%Y-%m-%d %H:%M:%S')" "$project" "$port"
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    printf 'Trigger: %s | commit: %s\n' "$GITHUB_EVENT_NAME" "$GITHUB_SHA"
else
    printf 'Trigger: manual invocation.\n'
fi
uname -srm
"$PYTHON_BIN" --version
docker version --format 'Docker Engine {{.Server.Version}}'
docker compose version
git -C "$PROJECT_DIR" status --short --branch || true
printf 'Original Section 3 worker before the release exercise:\n'
original_id=$(original ps --quiet worker)
if [[ -n $original_id ]]; then
    original_identity=$(identity "$original_id")
    printf '%s\n' "$original_identity"
    "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url http://127.0.0.1:18080 --only health
fi
(cd "$PROJECT_DIR" && shasum -a 256 app.py Dockerfile compose.yaml README.md requirements.txt examples/*) \
    > "$out/source-baseline.sha256"

printf '\n=== Known-good release ===\n'
if [[ -n ${VERIFIED_IMAGE_TAG:-} || -n ${VERIFIED_IMAGE_ID:-} ]]; then
    if [[ -z ${VERIFIED_IMAGE_TAG:-} || -z ${VERIFIED_IMAGE_ID:-} ||
          $(image_id "$good_tag") != "$VERIFIED_IMAGE_ID" ]]; then
        printf 'The staging image does not match the image verified by CI.\n' >&2
        exit 1
    fi
    printf 'Using the image verified by CI: %s %s\n' "$good_tag" "$VERIFIED_IMAGE_ID"
else
    bash "$DEVOPS_DIR/ci.sh" "$PROJECT_DIR" "$good_tag"
fi
bash "$DEVOPS_DIR/deploy.sh" "$project" "$port" "$good_tag"
good_cid=$(staging ps --quiet worker)
good_identity=$(identity "$good_cid")
good_image=$(image_id "$good_tag")
printf 'Known-good container and image: %s\n' "$good_identity"

# Generate two controlled faults in disposable copies. Source and fixtures stay untouched.
"$PYTHON_BIN" - "$PROJECT_DIR" "$work" <<'PY'
from pathlib import Path
from shutil import copy2
import sys

project, work = map(Path, sys.argv[1:])
marker = "    outcome = 'missing_evidence' if missing else 'ready_for_review'\n"
source = (project / "app.py").read_text()
assert source.count(marker) == 1, "The controlled fault needs to be revised for the current checker."
regressions = {
    "pre": ("", "    if 'transaction_channel' in missing:\n"
                 "        missing.remove('transaction_channel')\n"),
    "post": ("from os import environ\n", "    if environ.get('APP_ENV') == 'staging' and 'transaction_channel' in missing:\n"
                                         "        missing.remove('transaction_channel')\n"),
}
for name, (prefix, condition) in regressions.items():
    context = work / name
    context.mkdir()
    for file in (".dockerignore", "Dockerfile", "requirements.txt", "compose.yaml"):
        copy2(project / file, context / file)
    (context / "app.py").write_text(prefix + source.replace(marker, condition + marker))
PY
(cd "$work" && shasum -a 256 pre/app.py post/app.py) > "$out/fault-source.sha256"

printf '\n=== Pre-deployment contract regression ===\n'
{
    printf '%s | BLOCKED RELEASE | %s at port %s\n' "$run_label" "$project" "$port"
    printf 'Candidate tag (proposed): %s\n' "$blocked_tag"
    if bash "$DEVOPS_DIR/ci.sh" "$work/pre" "$blocked_tag"; then
        printf 'ERROR: the injected regression unexpectedly passed.\n' >&2
        exit 1
    else
        status=$?
    fi
    printf 'Pre-deployment CI exit code: %s\n' "$status"
    [[ $status == 1 ]]
    if docker image inspect "$blocked_tag" >/dev/null 2>&1; then
        printf 'ERROR: the blocked candidate was built.\n' >&2
        exit 1
    fi
    [[ $(identity "$(staging ps --quiet worker)") == "$good_identity" ]]
    printf 'Same running container and image: %s\n' "$good_identity"
    "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url "$url" --only health
    "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url "$url" --only missing-channel
} 2>&1 | tee "$out/blocked-release.txt"
grep -Fq 'PROMOTION BLOCKED: source contract failed before the image build.' "$out/blocked-release.txt"

printf '\n=== Staging-only contract regression ===\n'
bash "$DEVOPS_DIR/ci.sh" "$work/post" "$candidate_tag"
"$PYTHON_BIN" "$DEVOPS_DIR/monitor_staging.py" "$url" "$work/done" > "$out/staging-probes.txt" &
monitor_pid=$!
sleep 0.65
if bash "$DEVOPS_DIR/deploy.sh" "$project" "$port" "$candidate_tag" 2>&1 | tee "$out/post-deployment.txt"; then
    printf 'ERROR: the staging-only regression was not rejected.\n' >&2
    exit 1
else
    status=$?
fi
[[ $status == 1 ]]
grep -Fq 'ROLLBACK VERIFIED:' "$out/post-deployment.txt"
sleep 0.65
touch "$work/done"
wait "$monitor_pid"
monitor_pid=

{
    printf '%s | RESTORED RELEASE | %s at port %s\n' "$run_label" "$project" "$port"
    grep -E '^(STAGING REJECTED:|Restoring recorded image:|TIMING rollback|ROLLBACK VERIFIED:)' "$out/post-deployment.txt"
    restored_id=$(docker inspect --format '{{.Image}}' "$(staging ps --quiet worker)")
    [[ $restored_id == "$good_image" ]]
    printf 'Confirmed running image ID matches original known-good ID: %s\n' "$restored_id"
    "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url "$url" --only health
    "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url "$url" --only missing-channel
} 2>&1 | tee "$out/restored-release.txt"

printf '\n=== Staging probe observations ===\n'
cat "$out/staging-probes.txt"
printf '\n=== Original release after the exercise ===\n'
if [[ -n $original_id ]]; then
    [[ $(identity "$(original ps --quiet worker)") == "$original_identity" ]]
    printf 'Original container and image unchanged: %s\n' "$original_identity"
    "$PYTHON_BIN" "$DEVOPS_DIR/check_api.py" --url http://127.0.0.1:18080 --only health
fi
(cd "$PROJECT_DIR" && shasum -a 256 -c "$out/source-baseline.sha256")
printf '%s complete at %s UTC. Evidence: %s/\n' \
    "$run_label" "$(date -u '+%Y-%m-%d %H:%M:%S')" "$evidence_dir"
