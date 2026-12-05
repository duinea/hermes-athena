import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from packages.runtime.api import analyst
from packages.runtime.db import audit, one, rows, tx, uid
from packages.runtime.jobs import enqueue

router = APIRouter()


def match_history(cur, key):
    return rows(
        cur,
        """select m.id,m.reference_id,m.actor,m.reason,m.created_at,r.subject_key
             from entity_matches m left join reference_records r on r.id=m.reference_id
             where m.entity_id=:i order by m.created_at desc,m.id desc fetch first 50 rows only""",
        i=key,
    )


def candidates(cur, row):
    return rows(
        cur,
        """select id,subject_key,snapshot,json_value(body,'$.subject_name') subject_name
          from reference_records r where dataset=:d and json_value(body,'$.subject_type')=:t
          and (lower(json_value(body,'$.subject_name'))=lower(:n) or exists
             (select 1 from json_table(r.body,'$.aliases[*]' columns(alias_name varchar2(200 char) path '$')) j
              where lower(j.alias_name)=lower(:n)) or subject_key=:k)
          order by snapshot desc,id fetch first 40 rows only""",
        d=row["dataset"],
        t=row["entity_type"],
        n=row["label"],
        k=next(iter(json.loads(row["identifiers"])), None),
    )


def matched_identifier(cur, entity_id, identifiers):
    if not entity_id:
        return None
    match = one(
        cur,
        """select r.subject_key from entity_matches m left join reference_records r on r.id=m.reference_id
          where m.entity_id=:i order by m.created_at desc,m.id desc fetch first 1 row only""",
        i=entity_id,
    )
    return match["subject_key"] if match else next(iter(json.loads(identifiers)), None)


class Match(BaseModel):
    reference_id: UUID | None
    reason: str = Field(min_length=3, max_length=900)


@router.post("/api/entities/{key}/match")
def match(key: UUID, data: Match, who=Depends(analyst)):
    key = str(key)
    decision = uid()
    with tx() as cur:
        ent = one(cur, "select * from entities where id=:i for update", i=key)
        if not ent:
            raise HTTPException(404)
        rid = str(data.reference_id) if data.reference_id else None
        if rid:
            ref = one(cur, "select dataset,body from reference_records where id=:i", i=rid)
            if not ref:
                raise HTTPException(404)
            target = json.loads(ref["body"])
            identifiers = json.loads(ent["identifiers"])
            if (
                ref["dataset"] != ent["dataset"]
                or target["subject_type"] != ent["entity_type"]
                or identifiers
                and target["subject_key"] not in identifiers
            ):
                raise HTTPException(409, "Identificatori, tip sau dataset incompatibil")
        cur.execute(
            "insert into entity_matches(id,entity_id,reference_id,reason,actor) values(:1,:2,:3,:4,:5)",
            [decision, key, rid, data.reason, who["username"]],
        )
        with cur.connection.cursor() as affected:
            affected.execute(
                "select id from current_claims where subject_id=:k or object_id=:k", k=key
            )
            for (claim_id,) in affected:
                enqueue(
                    cur,
                    "reassess",
                    dict(claim_id=claim_id, trigger=decision),
                    decision + ":" + claim_id,
                )
        audit(cur, who["username"], "entity.match", key)
    return {"id": decision}
