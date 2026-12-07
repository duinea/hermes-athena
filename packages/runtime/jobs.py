import json
import logging
import time
from contextlib import contextmanager
from threading import Event, Thread

import oracledb

from . import gpu_slot
from .db import dump, one, tx, uid

LEASE = 120
LIMIT = 3


def enqueue(cur, kind, payload, key=None):
    job_id = uid()
    try:
        cur.execute(
            """insert into jobs(id,kind,payload,dedupe_key,state,attempts)
                       values(:1,:2,:3,:4,'pending',0)""",
            [job_id, kind, dump(payload), key],
        )
    except oracledb.IntegrityError as exc:
        if exc.args[0].code != 1 or key is None:
            raise
        return one(cur, "select id from jobs where dedupe_key=:k", k=key)["id"]
    return job_id


def claim(on_failure):
    with tx() as cur:
        cur.prefetchrows = 0
        cur.arraysize = 1
        cur.execute(
            """select id,kind,payload,attempts from jobs where
            (state='pending' and attempts<:n and available_at<=systimestamp) or
             (state='running' and lease_until<systimestamp)
            order by available_at,created_at for update skip locked""",
            n=LIMIT,
        )
        item = cur.fetchone()
        if not item:
            return None
        cur.execute(
            """update job_attempts set ended_at=systimestamp,outcome='lease_expired'
                       where job_id=:1 and ended_at is null""",
            [item[0]],
        )
        if item[3] >= LIMIT:
            cur.execute(
                "update jobs set state='failed',finished_at=systimestamp,error_code='lease_expired' where id=:1",
                [item[0]],
            )
            on_failure(cur, item[0], item[1], json.loads(item[2]), "lease_expired")
            return None
        token = uid()
        cur.execute("insert into job_attempts(id,job_id) values(:1,:2)", [token, item[0]])
        cur.execute(
            """update jobs set owner_token=:t,state='running',attempts=attempts+1,
            lease_until=systimestamp+numtodsinterval(:sec,'SECOND') where id=:i""",
            t=token,
            sec=LEASE,
            i=item[0],
        )
        return item[0], item[1], json.loads(item[2]), token


@contextmanager
def owned(job, *, final=False):
    """Fence all durable output against a worker whose lease has been reclaimed."""
    with tx() as cur:
        if not one(
            cur,
            """select id from jobs where id=:i and owner_token=:t
                and state='running' and lease_until>systimestamp for update""",
            i=job[0],
            t=job[3],
        ):
            raise RuntimeError("lease_lost")
        yield cur
        if final:
            cur.execute(
                "update jobs set state='done',error_code=null,finished_at=systimestamp where id=:1",
                [job[0]],
            )
            cur.execute(
                "update job_attempts set ended_at=systimestamp,outcome='done' where id=:1", [job[3]]
            )
        else:
            cur.execute(
                """update jobs set lease_until=systimestamp+numtodsinterval(:s,'SECOND')
                     where id=:i and state='running'""",
                s=LEASE,
                i=job[0],
            )


def renew(job, stop):
    while not stop.wait(LEASE // 3):
        try:
            with tx() as cur:
                cur.execute(
                    """update jobs set lease_until=systimestamp+numtodsinterval(:s,'SECOND')
                    where id=:i and state='running' and owner_token=:t and lease_until>systimestamp""",
                    s=LEASE,
                    i=job[0],
                    t=job[3],
                )
                if not cur.rowcount:
                    return
        except oracledb.Error:
            logging.warning("lease renewal unavailable")


def run_one(handlers, on_failure):
    job = claim(on_failure)
    if job is None:
        return False
    stop = Event()
    thread = Thread(target=renew, args=(job, stop), daemon=True)
    thread.start()
    try:
        handlers[job[1]](job, job[2])
    except Exception as exc:
        code = getattr(exc, "code", None) or type(exc).__name__
        if isinstance(exc, oracledb.Error):
            code = exc.args[0].full_code
        with owned(job) as cur:
            cur.execute(
                "update job_attempts set ended_at=systimestamp,outcome=:1 where id=:2",
                [str(code)[:100], job[3]],
            )
            cur.execute(
                """update jobs set state=case when attempts>=:n then 'failed' else 'pending' end,
                error_code=:err, available_at=systimestamp+numtodsinterval(10*power(2,attempts),'SECOND')
                where id=:i""",
                n=LIMIT,
                err=str(code)[:100],
                i=job[0],
            )
            if (
                one(cur, "select state from jobs where id=:i", i=job[0])["state"]
                == "failed"
            ):
                cur.execute(
                    "update jobs set finished_at=systimestamp where id=:1", [job[0]]
                )
                on_failure(cur, job[0], job[1], job[2], str(code)[:100])
    finally:
        stop.set()
        thread.join(timeout=1)
    return True


def run(handlers, on_failure):
    while True:
        try:
            if gpu_slot.enabled():
                with tx() as cur:
                    cur.execute("""select 1 from jobs where (state='pending' and attempts<:n
                        and available_at<=systimestamp) or (state='running' and lease_until<systimestamp)
                        fetch first 1 row only""", n=LIMIT)
                    pending = bool(cur.fetchone())
                if not pending:
                    time.sleep(2)
                    continue
            with gpu_slot.job_slot():
                worked = run_one(handlers, on_failure)
            if not worked:
                time.sleep(2)
        except Exception as exc:
            logging.warning("worker cycle: %s", type(exc).__name__)
            time.sleep(3)
