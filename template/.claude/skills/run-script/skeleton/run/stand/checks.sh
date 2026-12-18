#!/usr/bin/env bash
# Runs the behaviour checks of run/checks/ – on the stand with the branch image, after
# the regression step. Sourced by run/run_linux.sh.

# value of a header key of a check: "# Key: value"
check_header() { # file key
    sed -nE "s/^# $2: (.*)$/\1/p" "$1" | head -n 1
}

# After a failed check: return the stand to its initial state so the next check does
# not fail for someone else's reason. A failed restore does not stop the others.
# TODO: project state – stubs, stopped services, queue bindings, time-shifted rows,
# switched-on override files
checks_restore() {
    : # (some_service_start) || true
}

# Every run/checks/NN_*.sh in number order, each in its own subshell: variables and
# functions of one check are not visible to another. A failed check does not stop the
# rest: one run shows every cause. Failed ones go to CHECKS_FAILED; checks_verdict at the
# end of the scenario fails the run, after the schema check and the rollback
CHECKS_FAILED=()
checks_run() {
    local files=(run/checks/[0-9][0-9]_*.sh) file title since mode started rc
    [[ -f "${files[0]}" ]] || stop "no checks in run/checks/."
    echo "  checks: ${#files[@]}"
    for file in "${files[@]}"; do
        title="$(check_header "$file" Title)"
        since="$(check_header "$file" Since)"
        mode="$(check_header "$file" Mode)"
        [[ -n "$title" && -n "$since" && -n "$mode" ]] || stop "${file}: header lacks Title, Since or Mode."
        echo
        echo "--- ${file#run/checks/}: ${title} (Since: ${since}; $(date '+%H:%M:%S'))"
        # TODO: a project switch that needs a restart, e.g. a feature flag:
        # [[ "$mode" == any || "$mode" == "$(mode_state)" ]] || mode_switch "$mode"
        started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        # not "( … ) || rc=$?": inside such a list bash turns set -e off
        rm -f "$OVR_DIR/check_finished"
        set +e
        (
            set -e
            stop() { echo "  FAILED: $*" >&2; exit 1; }
            # shellcheck disable=SC1090
            source "$file"
            touch "$OVR_DIR/check_finished"
        )
        rc=$?
        set -e
        # exit 0 in the middle of a file is not a pass: the rest of the check did not run
        if [[ "$rc" == 0 && ! -e "$OVR_DIR/check_finished" ]]; then
            echo "  FAILED: the file did not run to the end." >&2
            rc=1
        fi
        if [[ "$rc" == 0 ]]; then
            ok "$title"
            continue
        fi
        CHECKS_FAILED+=("$file")
        echo "  ${file}: code ${rc}; logs of the service under test since ${started}:"
        # TODO: docker logs --since "$started" "$(app ps -q worker)" 2>&1 | tail -n 60 || true
        checks_restore
    done
    echo
    echo "  checks ${#files[@]}, passed $(( ${#files[@]} - ${#CHECKS_FAILED[@]} ))"
    [[ ${#CHECKS_FAILED[@]} == 0 ]] || echo "  failed: ${CHECKS_FAILED[*]}; schema check and rollback go on."
}

# Verdict of the checks – the last step of the scenario
checks_verdict() {
    [[ ${#CHECKS_FAILED[@]} == 0 ]] || stop "not all run/checks/ passed, the other steps passed."
}
