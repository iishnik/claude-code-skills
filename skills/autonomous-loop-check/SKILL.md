---
name: autonomous-loop-check
description: "Pre-flight checklist before starting any autonomous loop or daemon (agent on a schedule, auto-poster, self-healing job): retry limits, anti-burst caps, singleton lock, idempotent side effects, verified stop. Use when asked to 'start a daemon', 'run this on a schedule', 'make it run by itself', 'check this loop', or before enabling cron/launchd/systemd for an agent."
---

# Autonomous loop pre-flight

Unattended loops fail in a small number of ways: the same post goes out three times, a burst of 40 messages leaves in a minute, a "self-healing" job starts repairing itself. Almost every time, the loop was started without one of the eight items below.

Go through **all eight**. Any "no" means: do not start it, fix that first.

## Does it need to be a loop at all?

Only if the task repeats at least weekly, a machine can verify the result, and there is a budget for the runs. Otherwise run it by hand, or use a plain timer without an LLM in the loop.

## Checklist

1. **A machine checks "done".** Done is a command with an exit code (tests green, value within tolerance, the post is visible via API), not "the agent thinks it worked". The checker is not the agent that did the work.
2. **Boundaries sit next to the goal.** State what is forbidden: deleting or weakening tests, editing its own rules or gates, touching production config. If the only goal is "all tests green", an agent will delete the failing test.
3. **Retry limit.** For example `MAX_RETRIES = 3` per task, then stop and alert a human. No infinite retries, no "wait and try again" inside the loop.
4. **Anti-burst caps.** A ceiling per time window (`MAX_ACTIONS_PER_HOUR`), a minimum pause between actions of the same type, a daily budget. Hitting a cap stops the daemon and alerts; it does not "wait it out".
5. **Singleton.** Exactly one instance: `fcntl.flock` on a lock file, or a supervisor plus a PID check. Two daemons means duplicates. Verify the supervisor does not start a second copy on restart.
6. **Idempotent side effects.** Posting, ordering, messaging go through an atomic claim (see `approval-ledger`). A restart after a crash must not repeat the effect.
7. **Stop is verified by effect.** A stop flag is read on every iteration. After stopping, confirm there are no new actions (the latest log or DB row is older than N minutes). `pgrep` is not proof: the supervisor may have restarted the process.
8. **Humans decide** anything that leaves the system (public posts, money, orders), changes the loop's own rules or prompts, deletes data, or declares a critical task complete. That goes through an approval flow, not automation.

## Also

- Resolve every question the agent might ask mid-run **before** the run. In a loop it will not ask; it will finish with the wrong answer.
- A loop that rewrites itself gets stricter review, not looser: a human looks before changes apply.
- `dry_run=True` by default; a human switches on live mode. Test that dry run really makes no external calls.
- Log every decision and its reason, with rotation. Never swallow errors.
- Roll out in three steps: run once by hand, then as a callable skill or subagent, then on a schedule.

## Quick checks

```bash
pgrep -fl <script> | wc -l            # expect 0 or 1
sqlite3 state.db "select count(*) from actions where ts > strftime('%s','now','-1 hour')"
tail -n 50 loop.log                   # every iteration logged, with a reason
```

## Output

A table of eight rows: item / yes / no / what to fix. If any row is "no", do not start the loop and say exactly what to add.
