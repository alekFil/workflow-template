#!/usr/bin/env bash
# Production state for the rehearsal: versions, schema, configuration.
# Changes once after every production rollout – together with the table
# "Production state" in .claude/stand.md. The rollout scenario takes
# the base and the rollback from here.

# TODO: versions of every service the release touches
PROD_APP="v0.0.0"
# PROD_WORKER="v0.0.0"
# schema revision on production
BASE_REVISION="000000000000"

# Reset to production state: drop the schema, migrate with the production image to the
# production revision, apply the production configuration files. TODO
prod_schema_reset() {
    STAND_UP=1
    # psql_run -q -c "DROP SCHEMA IF EXISTS app CASCADE" -c "CREATE SCHEMA app"
    # docker tag "${IMAGE}:${PROD_APP}" "${IMAGE}:latest"
    # migrate upgrade head
    # [[ "$(revision)" == "$BASE_REVISION" ]] || stop "revision $(revision), expected ${BASE_REVISION}."
    :
}

# Production configuration: a fixed copy of production plus the runbook steps applied
# since; verified by checksum or by reading the active configuration back. TODO
prod_config_apply() {
    # psql_run -q -f /sql/dev_prod_config.sql
    :
}
