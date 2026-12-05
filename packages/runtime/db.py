"""Oracle Thin connections. All application timestamps use UTC."""

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from uuid import uuid4

import oracledb

oracledb.defaults.fetch_lobs = False


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


def utc_fetch(cursor, metadata):
    if metadata.type_code == oracledb.DB_TYPE_TIMESTAMP_LTZ:
        return cursor.var(
            metadata.type_code,
            arraysize=cursor.arraysize,
            outconverter=lambda dt: dt.replace(tzinfo=timezone.utc),
        )


def utc_bind(cursor, value, arraysize):
    if isinstance(value, datetime):
        return cursor.var(
            oracledb.DB_TYPE_TIMESTAMP,
            arraysize=arraysize,
            inconverter=lambda dt: dt.astimezone(timezone.utc).replace(tzinfo=None),
        )


def dump(value):
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))


@lru_cache(maxsize=1)
def pool():
    return oracledb.create_pool(
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        dsn=os.environ["DB_DSN"],
        min=0,
        max=6,
        increment=1,
        getmode=oracledb.POOL_GETMODE_TIMEDWAIT,
        wait_timeout=5000,
    )


@contextmanager
def tx():
    with pool().acquire() as conn:
        conn.call_timeout = 15000
        with conn.cursor() as cur:
            cur.execute("alter session set time_zone = '+00:00'")
            schema = os.getenv("DB_SCHEMA")
            if schema:
                if schema != os.environ["APP"].upper() + "_OWNER" or schema not in {
                    "HERMES_OWNER",
                    "ATHENA_OWNER",
                }:
                    raise ValueError("invalid application schema")
                cur.execute("alter session set current_schema = " + schema)
            cur.outputtypehandler = utc_fetch
            cur.inputtypehandler = utc_bind
            try:
                yield cur
                conn.commit()
            except BaseException:
                conn.rollback()
                raise


def rows(cur, sql, **binds):
    cur.execute(sql, binds)
    keys = [field[0].lower() for field in cur.description]
    return [dict(zip(keys, row)) for row in cur]


def one(cur, sql, **binds):
    result = rows(cur, sql, **binds)
    return result[0] if result else None


def audit(cur, actor, action, target):
    cur.execute(
        "insert into audit_log(id,actor,action,target) values(:1,:2,:3,:4)",
        [uid(), actor, action, str(target)[:500]],
    )
