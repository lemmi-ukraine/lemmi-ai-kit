# A person asks to close the session

Read this when a person wants to end the whole session, also when it comes as a question ("can we close this session?") or with a step in it
("extract the lessons and prepare this session to be closed"). "Close this task" is not meant: that is the review of the one task. A brief
with a Close block goes first, then the project's own closing skill, then this page.

**The closing line alone is no close.** In one window people asked for these steps in 23 sessions: 11 answered with that line only, and in
11 of the 23 between 25 and 902 edits and commands had come after the last review.

Begin with `git status` and `git log`, never with what you remember: which tasks did this session touch, and what came after the last review
of each? Then take the steps in this order. One that already covers your last edit is not repeated: say so, with what shows it.

1. **Self-challenge.** What did nobody look at, over all tasks of the session?
2. **Completion review** of everything since the last one. "A review ran" is no answer: hold the commit it read against your last edit. Each
   task has its review and its [list of open faults](open-faults.md), or you name it as open.
3. **Lessons.** Run `task-learnings` for all tasks of the session, the work after the last review included.
4. **Hand-off.** Stop each watch, wake-up and schedule that this session set. One that has to go on is named, with who reads its result, and
   goes into `--running` of the closing line. When work is left, write the note from `.ai/templates/handoff.md`: it names its commit and, for
   each claim, the command that proves it. Then check it (`${CLAUDE_PLUGIN_ROOT}` is Core's installed folder, two levels above the folder
   that holds this skill's `SKILL.md`: this page is read by path, so the host fills the name in nowhere here; write that folder in its place):
   `uv run --no-project --directory "${CLAUDE_PLUGIN_ROOT}/src" python -B -m lemmi_ai_kit lint handoffs <the note> --project "<absolute project root>"`
   With nothing left, write no note, unless this session took the task from a hand-off: then write the task's last note as Step 9 of
   [review-checklist.md](review-checklist.md) says, and check it too.
5. **Summary**, at most 10 plain lines beside those of `close_state.py`. First what the person has to do; then every line `close_state.py` prints, one run for each task,
   never your own: after your last edit and commit, run the command on the first page of `post-task-review` with the task's `--slug`, and
   without `--finished` when the task has work left; then for each step what shows that it ran, or "not run" and why; what is left, with
   the line that starts the next session.

Whoever asks to close has not allowed you to push, to merge, to delete or to open a new session. Commit the session's own records (task
files, lessons) only where a rule of the project says so, each by its name; a file that somebody else has staged stays staged and out of
your commit.
