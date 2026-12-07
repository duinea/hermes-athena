import base64
import binascii

import oracledb
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasicCredentials

from . import gpu_slot, oidc
from .db import audit, one, rows, tx
from .users import matches


def security(authorization: str | None = Header(default=None)):
    if not authorization or len(authorization) > 8192:
        return None
    scheme, _, encoded = authorization.partition(" ")
    if oidc.config()["provider"] == "keycloak":
        return oidc.identity(encoded) if scheme.lower() == "bearer" else None
    if scheme.lower() != "basic":
        return None
    try:
        raw = base64.b64decode(encoded, validate=True).decode("utf-8")
        name, separator, password = raw.partition(":")
        if separator and name:
            return HTTPBasicCredentials(username=name, password=password)
    except (binascii.Error, UnicodeDecodeError):
        pass
    return None


def user(cred=Depends(security)):
    if isinstance(cred, dict):
        return cred
    if cred and len(cred.username) <= 120 and len(cred.password) <= 1024:
        with tx() as cur:
            record = one(
                cur,
                "select username,user_role,salt,verifier from app_users where username=:u",
                u=cred.username,
            )
        if record and matches(cred.password, record["salt"], record["verifier"]):
            return {"username": record["username"], "role": record["user_role"]}
    raise HTTPException(401, "Autentificare necesară")


def analyst(who=Depends(user)):
    if who["role"] not in ("admin", "analist"):
        raise HTTPException(403, "Acces de analist necesar")
    return who


def admin(who=Depends(user)):
    if who["role"] != "admin":
        raise HTTPException(403, "Acces de administrator necesar")
    return who


def base(name, tables):
    app = FastAPI(title=name, docs_url=None, redoc_url=None)
    app.get("/api/auth/config")(oidc.config)
    app.get("/api/me")(user)

    @app.exception_handler(oracledb.Error)
    async def db_error(_request, exc):
        return JSONResponse(
            {
                "detail": "Oracle indisponibil"
                if not isinstance(exc, oracledb.IntegrityError)
                else "Conflict de integritate"
            },
            status_code=409 if isinstance(exc, oracledb.IntegrityError) else 503,
        )

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        with tx() as cur:
            cur.execute("select count(*) from app_users")
        return {"status": "ok"}

    @app.get("/api/dashboard")
    def dashboard(who=Depends(user)):
        with tx() as cur:
            return {
                key: one(cur, f"select count(*) n from {table}")["n"]
                for key, table in tables.items()
            }

    @app.get("/api/gpu")
    def gpu(who=Depends(user)):
        return gpu_slot.status()

    @app.get("/api/jobs")
    def jobs(who=Depends(user)):
        with tx() as cur:
            return rows(
                cur,
                """select id,kind,state,state status,attempts,error_code,created_at,finished_at
                from jobs order by created_at desc fetch first 200 rows only""",
            )

    @app.get("/api/jobs/{job_id}/attempts")
    def attempts(job_id: str, who=Depends(user)):
        with tx() as cur:
            return rows(
                cur,
                """select started_at,ended_at,outcome from job_attempts
                    where job_id=:i order by started_at desc fetch first 100 rows only""",
                i=job_id,
            )

    @app.post("/api/jobs/{job_id}/retry")
    def retry(job_id: str, who=Depends(analyst)):
        with tx() as cur:
            cur.execute(
                """update jobs set attempts=0,state='pending',available_at=systimestamp
                    where id=:1 and state='failed'""",
                [job_id],
            )
            if not cur.rowcount:
                raise HTTPException(409, "Jobul nu este în stare de eroare")
            audit(cur, who["username"], "job.retry", job_id)
        return {"id": job_id}

    return app
