# Incident on production

A question of the owner about an error on production («what is happening?», a
screenshot) permits reading only. It is not a task and not a permission to change or
load production.

1. Before the first command, tell the owner what you will read and where.
2. Without a separate «yes»: logs, the status of containers and services, the version
   of migrations, row counts, `EXPLAIN` without `ANALYZE`, database settings.
3. Only after the owner's «yes»: a heavy query, a measurement under load, `EXPLAIN
   ANALYZE` on a large table, any write, a restart of a service. By default a
   measurement runs on a copy of the data or on synthetic data of the same volume.
4. The content of customer data (names, titles, texts) never goes into the chat or the
   report: only counts and identifiers.
5. Connect with the production host and the read-only role from `.claude/stand.md`,
   section «Production access». Do not use `sudo` or the owner role of the database.
   If the file names no read-only role, tell the owner before the first command.
6. The report of the incident lists every command run on production, in order.
7. A fix is a task: a card and the runner path of `/lead`.
