# Batch

«Step N» and a section name point to `.claude/skills/lead/SKILL.md`; «batch step N»
points to the list below. A single task without a batch gets its own pull request.

Steps 1–6 go for each task of the batch before the first run. Step 6 shows all the
tasks in one message and asks one question. The batch has a name: the branch of the
batch is `feature/<batch-name>`.

1. **Chain.** The tasks run one after another, also the independent ones: the agent
   of the task solves a conflict with the earlier tasks, not you at the end. Order by
   `depends`, then by `priority`. The first task starts from the integration branch,
   each next one from the branch of the last accepted task:

   ```bash
   python3 .claude/scripts/runner.py <slug> --no-pr
   python3 .claude/scripts/runner.py <next-slug> --base feature/<slug> --no-pr
   ```

   With `--no-pr` the runner pushes the task branch with `MERGE_MODE=pr` and opens no
   pull request; `next` of the result is `null`. The `/close` of the sandbox has
   deleted the card with `Closes-Task: <slug>`, so the branch of the batch carries
   the trailers of all accepted tasks. Every run of a batch task carries `--no-pr`:
   also a repeat from an attempt and `--accept-only` after `check-failed`.
2. **Review and keep the checks.** Steps 8 and 9 go for each task as usual, before
   the next task starts: the commit with the kept checks goes on the task branch and
   is pushed, so the next task starts from it. Do not open a pull request of the task
   and do not wait for a merge.
3. **A task not accepted.** The next task starts from the last accepted branch. Skip
   the tasks whose `depends` names a task not accepted. Do not stop the queue; name
   the skipped tasks in the final report. A repeat goes by «Run limits».
4. **A decision of the owner.** When a task needs the owner (the acceptance failed
   because of a change of behaviour or of a contract), do not deliver its branch and
   do not change the script. Set `waits: owner's decision: <question>` and `blocks:`
   (what the wait holds) on its card, take the next independent task and put the
   question into the final report. The owner answers all the questions of the batch
   at once. Do not wait for the owner. When no independent task is left, send the
   owner the questions by a push notification, if the session has one.
5. **Batch branch.** After the last task create `feature/<batch-name>` from the last
   accepted branch. Run the full project checks there. Then follow steps 1–6 of
   `.claude/skills/close/SKILL.md`: no card on this branch, so step 3 is skipped. The
   description of the pull request lists the tasks of the batch, each with its slug
   and title, the skipped tasks and the questions. It asks to keep every
   `Closes-Task:` line in a squash merge: otherwise `workflow.sh done` misses tasks.
6. **After the merge.** One watcher (`/close` step 6) and `finish-merge` (`/close`
   step 7) run for `feature/<batch-name>`. `finish-merge` also deletes the task
   branches the batch branch holds, here and on `origin`. Check that `workflow.sh
   done` shows every task of the batch.

With `MERGE_MODE=local` the chain is the same, and nothing is pushed. In batch
step 5 the steps of `/close` merge the batch branch into the target: run them only
after the owner agrees, as in step 10. Then delete the branch `feature/<slug>` of
each accepted task with `git branch -D` when `git cherry <target> feature/<slug>`
prints no line with `+`, and its attempts `attempt/<slug>-<n>` by the command of
step 5 of `/close`.

Your own work by hand during the queue (documents, cards) that blocks no task waits
uncommitted and goes into the batch branch in batch step 5, each change as a commit
of its own. Never a separate pull request in the middle of the queue: it moves the
integration branch, and the task branches would need a rebase.
