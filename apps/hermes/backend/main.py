import json
import re
import ipaddress
from uuid import UUID

import oracledb
from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, HttpUrl, model_validator

from packages.runtime.api import admin, analyst, base, user
from packages.runtime.db import audit, dump, one, rows, tx, uid

from .collector import checked
from .service import package_file, queue_poll, queue_url, source_view, start_export

app = base("Hermes", dict(sources="sources", articles="articles", exports="exports", jobs="jobs"))


class SourceForm(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    domains: list[str] = Field(min_length=1, max_length=24)
    rss_url: str | None = Field(default=None, max_length=2048)
    kind: str = Field(default="html", min_length=1, max_length=32)
    interval_minutes: int = Field(default=60, ge=1, le=525600)
    active: bool = True

    @model_validator(mode="after")
    def validate_source(self):
        for host in self.domains:
            if len(host) > 253 or not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", host):
                raise ValueError("Domeniu invalid")
        if self.rss_url:
            checked(self.rss_url, self.domains)
        return self


class Collect(BaseModel):
    source_id: UUID
    url: str = Field(max_length=2048)


@app.get("/api/sources")
def sources(who=Depends(user)):
    with tx() as cur:
        return [source_view(s) for s in rows(cur, """select s.*,t.site_url from sources s
                left join source_sites t on t.source_id=s.id order by s.name""")]


def save(cur, key, src):
    binds = dict(
        i=key,
        n=src.name,
        d=dump(src.domains),
        u=src.rss_url,
        k=src.kind,
        freq=src.interval_minutes,
        a=int(src.active),
    )
    cur.execute(
        """merge into sources s using (select :i id from dual) q on (s.id=q.id)
      when matched then update set name=:n,domains=:d,rss_url=:u,kind=:k,interval_minutes=:freq,active=:a
      when not matched then insert(id,name,domains,rss_url,kind,interval_minutes,active)
      values(:i,:n,:d,:u,:k,:freq,:a)""",
        binds,
    )
    for host in src.domains:
        cur.execute(
            """merge into domain_slots d using (select :1 host from dual) q on (d.host=q.host)
                      when not matched then insert(host) values(q.host)""",
            [host],
        )


@app.post("/api/sources")
def add(src: SourceForm, who=Depends(admin)):
    key = uid()
    with tx() as cur:
        save(cur, key, src)
        audit(cur, who["username"], "source.create", key)
    return {"id": key}


class SiteForm(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


@app.post("/api/sources/site", status_code=202)
def add_site(req: SiteForm, who=Depends(admin)):
    raw = req.url.strip()
    try:
        if any(ord(c) < 33 or c == chr(92) for c in raw):
            raise ValueError("invalid_url")
        parsed = HttpUrl(raw if "://" in raw else "https://" + raw)
        host = parsed.host
        site = str(parsed).split("#", 1)[0]
        checked(site, [host])
        if not host or "." not in host or host.endswith(".localhost"):
            raise ValueError("invalid_host")
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None
        if ip and not ip.is_global:
            raise ValueError("non_public_address")
        domains = [host]
        if not ip and not host.startswith("www.") and len(host) <= 249:
            domains.append("www." + host)
        src = SourceForm(name=host[:150], domains=domains)
    except ValueError:
        raise HTTPException(422, "Introdu o adresă HTTP sau HTTPS a unui site public.")
    key = uid()
    try:
        with tx() as cur:
            save(cur, key, src)
            cur.execute("insert into source_sites(source_id,site_url) values(:1,:2)", [key, site])
            job_id = queue_poll(cur, key, "discover", site, src.interval_minutes)
            cur.execute("update sources set last_result='discovery_pending' where id=:1", [key])
            audit(cur, who["username"], "source.discover", key)
    except oracledb.IntegrityError as exc:
        if exc.args[0].code != 1:
            raise
        with tx() as cur:
            if one(cur, "select source_id from source_sites where site_url=:u", u=site):
                raise HTTPException(409, "Acest site este deja în registru.") from exc
        raise
    return {"id": key, "job_id": job_id}


@app.patch("/api/sources/{key}")
def change(key: UUID, changes: dict, who=Depends(admin)):
    with tx() as cur:
        row = one(cur, "select * from sources where id=:i for update", i=str(key))
        if not row:
            raise HTTPException(404)
        try:
            src = SourceForm.model_validate({**source_view(row), **changes})
            site = one(cur, "select site_url from source_sites where source_id=:i", i=str(key))
            if site:
                checked(site["site_url"], src.domains)
        except ValueError:
            raise HTTPException(422, "Configurare invalidă")
        save(cur, str(key), src)
        audit(cur, who["username"], "source.update", key)
    return {"id": key}


@app.post("/api/collect")
def collect(req: Collect, who=Depends(analyst)):
    with tx() as cur:
        src = one(cur, "select domains from sources where id=:i and active=1", i=str(req.source_id))
        if not src:
            raise HTTPException(404, "Sursă inactivă sau inexistentă")
        try:
            checked(req.url, json.loads(src["domains"]))
        except ValueError:
            raise HTTPException(422, "URL în afara domeniilor permise")
        key = queue_url(cur, str(req.source_id), req.url)
        audit(cur, who["username"], "collect.request", key)
        return {"id": key}


@app.get("/api/articles")
def articles(who=Depends(user)):
    with tx() as cur:
        cur.execute("""select r.id,json_value(r.body,'$.title'),r.article_id,r.collected_at,s.name,
           (select count(distinct r2.article_id) from revisions r2 where r2.text_hash=r.text_hash)
           from revisions r join articles a on a.id=r.article_id join sources s on s.id=a.source_id
           order by r.collected_at desc fetch first 200 rows only""")
        return [
            dict(
                id=i,
                revision_id=i,
                title=t,
                article_id=a,
                collected_at=d,
                source_name=s,
                duplicate_count=n,
            )
            for i, t, a, d, s, n in cur
        ]


@app.get("/api/articles/{key}")
def article(key: UUID, who=Depends(user)):
    with tx() as cur:
        row = one(cur, "select body from revisions where id=:i", i=str(key))
        if not row:
            raise HTTPException(404)
        return {"id": key, **json.loads(row["body"])}


@app.get("/api/exports")
def exports(who=Depends(user)):
    with tx() as cur:
        return rows(
            cur,
            """select e.id,e.created_at,e.state,e.state status,
                    (select count(*) from outbox o where o.export_id=e.id) revision_count
                    from exports e order by created_at desc fetch first 200 rows only""",
        )


@app.post("/api/exports")
def reserve(who=Depends(analyst)):
    with tx() as cur:
        return {"id": start_export(cur, who["username"])}


@app.get("/api/exports/{key}/download")
def download(key: UUID, who=Depends(user)):
    with tx() as cur:
        if not one(cur, "select id from exports where id=:i and state='ready'", i=str(key)):
            raise HTTPException(404)
        audit(cur, who["username"], "export.download", key)
    path = package_file(str(key))
    return FileResponse(path, filename=path.name, media_type="application/zip")
