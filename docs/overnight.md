# Running the overnight crew

For unattended runs of the `/overnight` skill. Fill in the Build and Test commands in `CLAUDE.md` first.

## Start
1. Make sure the machine stays awake (power settings or a keep-awake tool) and the remote has branch protection.
2. Start an interactive session with the pre-approved profile and no prompts:
   `claude --permission-mode dontAsk --settings .claude/overnight.settings.json`
   `dontAsk` denies every call that has no allow rule, so the run cannot hang on a prompt. Add allow rules for your build, test and lint commands to `overnight.settings.json` first.
3. Type `/overnight <issues or repo>, stop 07:30, budget 3h / $20`. Answer the intake questions and the preflight, approve the plan, then leave.

## What is enforced and what is not
- Enforced by settings: pushes to main or master, force pushes and `gh pr merge` are denied; secret files cannot be read; migrations cannot be edited. Only `overnight/*` branches and draft PRs are allowed. Ask rules beat allow rules, so the starter has no broad ask on `git push`.
- Not enforced: the stop time and the budget. The model cannot hold its own clock or count its spend. Use a runner-level hard stop (a scheduled task that ends the session, or a spend cap if your plan offers one; check `claude --help`) and say so in intake.
- Deny rules match the command text Claude writes; they are not a security boundary. The real guard is branch protection on the main branch: no direct pushes, required review, required checks.
- Unverified: whether a user-invoked skill can be started in a headless `claude -p` run. Use the interactive start above.

## Files the run writes
`.overnight/NOTES.md` (commands, seams, risky files, intake answers) and `.overnight/LOG.md` (every step, command and result). Both are git-ignored scratch; the draft PRs are the deliverable.
