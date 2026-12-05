from apps.athena.backend.analysis import analyze, reassess
from apps.athena.backend.importer import import_file
from packages.runtime.jobs import run


def failed(cur, job_id, kind, payload, reason):
    if kind == "import":
        cur.execute(
            "update imports set state='error',detail=:1 where id=:2", [reason, payload["id"]]
        )
    elif kind == "analyze":
        cur.execute(
            "update analysis_runs set state='interrupted',finished_at=systimestamp where job_id=:1 and state='running'",
            [job_id],
        )
        cur.execute(
            "update doc_versions set analysis_state='analysis_error' where id=:1 and analysis_state='running'",
            [payload["id"]],
        )


if __name__ == "__main__":
    run({"import": import_file, "analyze": analyze, "reassess": reassess}, failed)
