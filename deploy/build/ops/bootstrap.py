"""One-time Oracle provisioning, executed only in the migration Job init container."""
import os
import re
import time

import oracledb

app = os.environ["APP"].upper()
if app not in {"ATHENA", "HERMES"}:
    raise ValueError("unexpected schema name")
deadline = time.monotonic() + 1200
while True:
    try:
        conn = oracledb.connect(user="SYSTEM", password=os.environ["ORACLE_PWD"],
                                dsn=os.environ["DB_DSN"], tcp_connect_timeout=5)
        break
    except oracledb.Error:
        if time.monotonic() > deadline:
            raise TimeoutError("Oracle readiness timeout") from None
        time.sleep(8)
with conn, conn.cursor() as cur:
    for suffix in ("OWNER", "RUN"):
        name = f"{app}_{suffix}"
        password = os.environ[f"{suffix}_PASSWORD"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]{18,30}", password):
            raise ValueError("password format for development secret")
        cur.execute("select 1 from dba_users where username=:1", [name])
        if not cur.fetchone():
            cur.execute(f'create user {name} identified by "{password}"')
        cur.execute(f"grant create session to {name}")
        if suffix == "OWNER":
            cur.execute(f"grant create table, create view to {name}")
            cur.execute(f"alter user {name} quota 12G on users")
