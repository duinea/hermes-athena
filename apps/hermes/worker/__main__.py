from apps.hermes.backend.service import collect, export
from packages.runtime.jobs import run


def failed(cur, job_id, kind, payload, reason):
    if kind == "export":
        cur.execute("update exports set state='failed' where id=:1", [payload["id"]])
    else:
        cur.execute("update sources set last_result=:1 where id=:2", [reason, payload["source_id"]])


if __name__ == "__main__":
    run({"collect": collect, "rss": collect, "discover": collect, "export": export}, failed)
