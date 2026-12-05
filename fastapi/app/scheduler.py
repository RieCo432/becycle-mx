"""
The in-app periodic job scheduler.

Plain asyncio, no external dependencies: one background task per job, started
in FastAPI's lifespan and kept ticking on a fixed interval for the whole
lifetime of the process. The jobs ship with the image, so every site gets the
same schedule on deploy - no per-Pi crontab to keep in sync (the recurring
cleanup jobs in the README migrate onto this mechanism as we get to them).

Job contract: a sync `job(db)` callable (the scheduler hands it a session)
that is idempotent - state lives in the DB, so a missed tick (app down at
tick time) is not a failure: the next tick just re-scans current state.

Safety:
- In-process: an asyncio lock per job means a slow tick never stacks a second
  one behind it.
- Cross-process: a Postgres advisory lock (held for the tick, on the same
  session) means two processes on the same database - a dev server and the
  container, a future `--workers 2` - don't both run the same tick; the loser
  of the lock skips it.

Skips, failures (with traceback) and whatever a job prints itself go to
stdout - visible in `docker logs`, replacing the old cron mail. Routine
tick start/done lines are deliberately NOT printed: they fire on every tick
of every job and would clog journalctl in production (#520).
"""
import asyncio
import traceback
from dataclasses import dataclass
from typing import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.db import SessionLocal


@dataclass
class Job:
    name: str
    interval_seconds: int
    func: Callable[[Session], None]  # sync, idempotent, opens no session of its own


def run_tick(job: Job) -> None:
    """Run one iteration of a job: session + advisory lock + logging.

    Called by the job loop on every tick, and directly by tests (no loop
    needed).
    """
    db = SessionLocal()
    try:
        # Session-scoped advisory lock: acquire and release must be the same
        # backend connection, hence one session for the whole tick. If
        # another process holds it, skip this tick (loudly, but calmly).
        if db.scalar(text("SELECT pg_try_advisory_lock(hashtext(:name))"), {"name": job.name}) is not True:
            print(f"[scheduler] {job.name}: skipped - another process holds the lock")
            return

        # Deliberately no routine "tick start/done" prints here: they fire on
        # every tick of every job and would clog journalctl in production
        # (#520). The useful signals — lock-skip, tick failed (+ traceback),
        # and whatever the job itself prints (e.g. "N client(s) notified") —
        # all fire rarely and stay.
        try:
            job.func(db)
        finally:
            db.execute(text("SELECT pg_advisory_unlock(hashtext(:name))"), {"name": job.name})
    except Exception:
        print(f"[scheduler] {job.name}: tick failed")
        traceback.print_exc()
    finally:
        db.close()


def stub_tick(db: Session) -> None:
    """A do-nothing tick that proves the mechanism (lock, session, logging) works.

    Registered until real jobs - #515's nudge scan first, then the jobs
    migrated off cron - replace it.
    """
    return None


async def _job_loop(job: Job) -> None:
    in_process_lock = asyncio.Lock()
    while True:
        await asyncio.sleep(job.interval_seconds)
        if in_process_lock.locked():
            print(f"[scheduler] {job.name}: skipped - previous tick still running")
            continue
        async with in_process_lock:
            # sync DB work off the event loop
            await asyncio.to_thread(run_tick, job)


_tasks: list[asyncio.Task] = []


def start(jobs: list[Job]) -> None:
    """Start one background task per job. Called from the app's lifespan."""
    if _tasks:
        print("[scheduler] start() called but jobs are already running - ignoring")
        return
    for job in jobs:
        _tasks.append(asyncio.create_task(_job_loop(job)))
    print(f"[scheduler] started {len(jobs)} job(s): {', '.join(job.name for job in jobs)}")


async def stop() -> None:
    """Cancel all jobs and wait for in-flight ticks to settle. Called from the app's lifespan shutdown."""
    for task in _tasks:
        task.cancel()
    results = await asyncio.gather(*_tasks, return_exceptions=True)
    _tasks.clear()
    for result in results:
        # CancelledError (a BaseException, raised by our cancel() on shutdown)
        # is expected; anything else is a bug worth surfacing.
        if isinstance(result, Exception):
            print(f"[scheduler] a job task exited with an error: {result!r}")
    print("[scheduler] stopped")
