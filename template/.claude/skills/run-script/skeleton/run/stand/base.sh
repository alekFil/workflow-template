#!/usr/bin/env bash
# Stand helpers shared by run/run_linux.sh and run/checks/. Sourced, never run directly.
# Project-specific parts are marked TODO.

# --- names of the stand (TODO) ----------------------------------------------------
# COMPOSE="docker compose --env-file ./.env"
# IMAGE="registry.example/your-app"
# NETWORK="your-net"
SHA="$(git rev-parse --short HEAD)"

step() { echo; echo "=== $* ($(date '+%H:%M:%S'))"; }
stop() { echo "$*" >&2; echo "Run not finished. Output – ${RUN_LOG}." >&2; exit 1; }
ok() { echo "  ok: $*"; }

# value of a key in .env, quotes stripped
env_value() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -E 's/^["\x27](.*)["\x27]$/\1/'; }

# override files and temporary SQL live in a mktemp directory, removed on exit.
# One override file per switchable state: its presence is the state, so checks running
# in a subshell see it too
OVR_DIR="$(mktemp -d)"
# MODE_OVR="$OVR_DIR/mode.yml"          # TODO: e.g. a feature flag for one check

# compose of the application with the active override files (TODO: paths)
app() {
    local files=() f
    for f in ${MODE_OVR:-}; do
        [[ ! -s "$f" ]] || files+=(-f "$f")
    done
    $COMPOSE -f ./compose/docker-compose.yml ${files[@]+"${files[@]}"} "$@"
}

# The trap stops only what the script started; shared infrastructure stays.
# On failure – logs of the services under test before they disappear
STAND_UP=""
shutdown() {
    local rc=$?
    step "stand shutdown"
    if [[ -n "$STAND_UP" && "$rc" != 0 ]]; then
        app logs --no-color --tail 120 || true    # TODO: services under test
    fi
    [[ -z "$STAND_UP" ]] || app down --remove-orphans || true
    rm -rf "$OVR_DIR"
    exit "$rc"
}
trap shutdown EXIT

# Read-only: nothing on the stand is touched until every condition holds
stand_preflight() {
    BRANCH="$(git branch --show-current)"
    [[ " ${BRANCHES[*]} " == *" ${BRANCH} "* ]] || stop "branch ${BRANCH}, expected one of: ${BRANCHES[*]}."
    [[ -z "$(git status --porcelain --untracked-files=no)" ]] || stop "uncommitted changes in the tree."
    git fetch -q origin
    [[ "$(git rev-parse HEAD)" == "$(git rev-parse "origin/${BRANCH}")" ]] \
        || stop "branch differs from origin/${BRANCH}: git pull."
    docker info >/dev/null 2>&1 || stop "Docker is not reachable."
    [[ -f .env ]] || stop "no .env."
    # TODO: .env equals the reference copy; keys the run relies on have expected values
    # TODO: outward-facing settings are EMPTY: chat ids, callback URLs, mail, cache resets
    #   [[ -z "$(env_value CHAT_ID)" ]] || stop "CHAT_ID is set: the run would post to a real chat."
    # TODO: time window of the test cases, if they depend on the time of day
}

# psql from a throwaway postgres container in the stand network (TODO: DSN, mounts)
psql_run() {
    docker run --rm -i --network "$NETWORK" \
        -v "$PWD/run/sql:/sql:ro" \
        postgres:16 psql "$DSN" -v ON_ERROR_STOP=1 "$@"
}
psql_value() { psql_run -q -tA -c "$1"; }
# database time with microseconds: window boundaries with second precision lose rows
utc_now() { psql_value "SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US') || '+00'"; }
