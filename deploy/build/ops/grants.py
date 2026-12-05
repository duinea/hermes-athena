"""Issue privileges only within the application schema, after successful migration."""
import os
from packages.runtime.db import tx

app = os.environ["APP"].upper()
if app not in {"ATHENA", "HERMES"}:
    raise ValueError("unknown application")
mutable = {"JOBS","JOB_ATTEMPTS","SOURCES","EXPORTS","OUTBOX","DOMAIN_SLOTS","DOC_VERSIONS",
           "ANALYSIS_RUNS","IMPORTS","BATCHES","ENTITIES","CLAIMS"}
with tx() as cur:
    cur.execute("select object_name, object_type from user_objects where object_type in ('TABLE','VIEW')")
    for name, kind in cur.fetchall():
        if name in {"MIGRATION_LOCK","SCHEMA_HISTORY"}:
            continue
        privileges = ["select"]
        if kind == "TABLE" and name not in {"APP_USERS","PRODUCER_SETTINGS"}:
            privileges.append("insert")
        if name in mutable:
            privileges.append("update")
        cur.execute(f'grant {", ".join(privileges)} on "{name}" to {app}_RUN')
