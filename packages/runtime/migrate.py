"""An explicit migration Job. A second session owns the lock across Oracle DDL commits."""

import hashlib
import os
import re
from pathlib import Path
from uuid import UUID

import oracledb

from .db import tx


def create(cur, sql):
    try:
        cur.execute(sql)
    except oracledb.DatabaseError as exc:
        if exc.args[0].code != 955:
            raise


def main():
    app = os.environ["APP"]
    if app not in {"hermes", "athena"}:
        raise ValueError("APP")
    root = Path(__file__).resolve().parents[2]
    with tx() as cur:
        create(cur, "create table migration_lock(id number primary key)")
        create(
            cur,
            "create table schema_history(id varchar2(100) primary key,digest varchar2(64) not null)",
        )
        try:
            cur.execute("insert into migration_lock values(1)")
        except oracledb.IntegrityError as exc:
            if exc.args[0].code != 1:
                raise
    with tx() as lock, tx() as cur:
        lock.execute("select id from migration_lock where id=1 for update wait 10")
        for path in [
            Path(__file__).with_name("common.sql"),
            *sorted((root / "apps" / app / "migrations").glob("*.sql")),
        ]:
            for number, sql in enumerate(path.read_text(encoding="utf-8").split(";")):
                if not sql.strip():
                    continue
                key = f"{path.name}.{number}"
                digest = hashlib.sha256(sql.strip().encode()).hexdigest()
                cur.execute("select digest from schema_history where id=:1", [key])
                applied = cur.fetchone()
                if applied:
                    if applied[0] != digest:
                        raise ValueError("applied migration changed: " + key)
                    continue
                # Migrations contain only named CREATE statements, replayable after an interrupted DDL commit.
                create(cur, sql)
                cur.execute("insert into schema_history values(:1,:2)", [key, digest])
                cur.connection.commit()
        if app == "hermes":
            producer = str(UUID(os.environ["PRODUCER_ID"]))
            dataset = os.getenv("DATASET", "real")
            if not re.fullmatch(r"real|demo:[a-z0-9][a-z0-9_-]{0,47}", dataset):
                raise ValueError("invalid dataset")
            cur.execute("select producer_id,dataset from producer_settings where singleton=1")
            existing = cur.fetchone()
            if existing is None:
                cur.execute("insert into producer_settings values(1,:1,:2)", [producer, dataset])
            elif existing != (producer, dataset):
                raise ValueError("database already belongs to a different producer or dataset")


if __name__ == "__main__":
    main()
