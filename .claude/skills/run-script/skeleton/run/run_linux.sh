#!/usr/bin/env bash
# Run on a machine with Docker, Linux. Claude Code rewrites this file for the current
# step; the owner runs it as is and does not copy commands from the chat.
#
# How to start: `git fetch && git switch <branch> && git pull`, then
# `bash run/run_linux.sh` from any directory.
# TODO: time window, if the test cases depend on the time of day; expected duration.
#
# Current step (YYYY-MM-DD): rollout rehearsal of <release> – <what changes, ADR>.
# Runbook: deploy/config/<release>/ – <its files in order>.
#
# Stand helpers – run/stand/, production state (base and rollback) – run/stand/prod.sh.
#
# Steps:
# 1. preflight: branch, clean tree, Docker, .env, outward-facing settings empty;
# 2. branch image, production images;
# 3. RESET of the schema to the production revision; branch migration forward, schema
#    check, migration back; production configuration;
# 4. base on production images: <cases>, answers recorded;
# 5. rollout by the runbook: <runbook files>, then the branch image;
# 6. REGRESSION against the base: <what is compared, expected count of pairs>;
# 7. all checks of run/checks/ – this release and earlier ones; a failed check does not
#    stop the others and steps 8–10, the run fails at the end;
# 8. schema check on the live stand;
# 9. rollback: <old version> on the new schema – <what must still work, what must be gone>;
# 10. cleanup of test data; the trap stops the stand – also on failure.
#
# The script resets the schema of the stand and leaves it after the rollback: <state>.
# It does not start or stop shared infrastructure.
#
# Output – run/run_linux.log (last run) and run/logs/run_linux-<UTC>-<commit>.log; both
# in .gitignore. After: tell Claude Code the log is ready, or paste the output.

set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p run/logs
RUN_LOG="run/logs/run_linux-$(date -u +%Y%m%dT%H%M%SZ)-$(git rev-parse --short HEAD).log"
exec > >(tee run/run_linux.log "$RUN_LOG") 2>&1
export RUN_LOG_ACTIVE=1

# task branch before the MR merge, or dev after it
BRANCHES=("feature/TODO-task" dev)
HEAD_REVISION="TODO"

source run/stand/base.sh
source run/stand/prod.sh
source run/stand/checks.sh
# source run/stand/regression.sh   # TODO: base and comparison helpers of the project

step "1. preflight"
stand_preflight

step "2. branch image; production: ${PROD_APP}"
# TODO: build the branch image, tag branch-${SHA}; pull production images, print digests
# [[ "$(image_id "${IMAGE}:${PROD_APP}")" != "$(image_id "${IMAGE}:branch-${SHA}")" ]] \
#     || stop "branch image equals ${PROD_APP}: nothing to compare."

step "3. RESET of the schema to ${BASE_REVISION}; branch migration; production configuration"
prod_schema_reset
# TODO: migrate upgrade head; schema check; migrate downgrade "$BASE_REVISION"
prod_config_apply

step "4. base on production images"
# TODO: start the stand on production images; run the unchanged-path cases;
# record the base window with microseconds: base_from="$(utc_now)"

step "5. rollout by the runbook"
# TODO: execute the runbook's own files – not paraphrased commands; repeat each
# idempotent file once and check that the repeat wrote nothing; switch the image

step "6. REGRESSION against the base"
# TODO: the same cases; compare by client and type, last answer in the window; count the
# pairs and require the expected non-zero count; any difference stops with the diff

step "7. behaviour checks: run/checks/"
checks_run

step "8. schema check on the live stand"
# TODO: psql_run -q -f /sql/check_schema_head.sql || stop "check_schema_head.sql failed."

step "9. rollback: ${PROD_APP} on the new schema"
# TODO: the runbook's rollback; prove the old version works on the new schema and
# configuration and that the new behaviour is gone

step "10. cleanup of test data"
# TODO

checks_verdict
echo
echo "Done: <what was proven>. Not checked: <what only the test contour shows>. Output – ${RUN_LOG}."
