"""Policy v1. A check counts once irrespective of the number of witnesses."""

import unicodedata
from typing import Protocol

from packages.runtime.db import rows

from .ontology import Reference


def normalize(value):
    return " ".join(unicodedata.normalize("NFC", value or "").casefold().split())


class ReferenceRepository(Protocol):
    def lookup(self, dataset, subject_key, subject_type, name, predicate, at, cutoff): ...


class LocalReferences:
    def __init__(self, cur):
        self.cur = cur

    def lookup(self, dataset, subject_key, subject_type, name, predicate, at, cutoff):
        # Return out-of-window records for an explicit incomparable result. Latest snapshot at cutoff wins.
        records = rows(
            self.cur,
            """select id,body from (
          select r.*,row_number() over(partition by record_key order by snapshot desc) rn
          from reference_records r where dataset=:ds and created_at<=:cutoff)
          where rn=1 and predicate=:pred and json_value(body,'$.subject_type')=:typ and
          (subject_key=:k or (:k is null and lower(json_value(body,'$.subject_name'))=lower(:name)))
          order by case when json_value(body,'$.valid_from')<=:dt and json_value(body,'$.valid_to')>=:dt
             then 0 else 1 end,record_key fetch first 101 rows only""",
            ds=dataset,
            k=subject_key,
            typ=subject_type,
            name=name,
            pred=predicate,
            dt=at.isoformat() if at else None,
            cutoff=cutoff,
        )
        return [(r["id"], Reference.model_validate_json(r["body"])) for r in records]


def summarize(checks, witnesses, incomparable=False):
    support = covered = 0
    positive = negative = False
    detail = []
    for check in checks:
        evidence = witnesses.get(check, {})
        signs = set(evidence.values())
        support += signs == {True}
        covered += bool(signs)
        positive |= True in signs
        negative |= False in signs
        detail.append(
            dict(
                id=check,
                support=[k for k, v in evidence.items() if v],
                oppose=[k for k, v in evidence.items() if not v],
            )
        )
    applicable = len(checks)
    if negative:
        status = "CONFLICTING" if positive else "REFUTED"
    elif applicable and support == applicable:
        status = "SUPPORTED"
    elif incomparable and not covered:
        status = "INDETERMINATE"
    else:
        status = "INSUFFICIENT_EVIDENCE"
    return dict(
        status=status,
        A=applicable,
        C=covered,
        M=support,
        evidence_support_score=round(100 * support / applicable, 2)
        if applicable and covered
        else None,
        verification_coverage=round(100 * covered / applicable, 2) if applicable else None,
        checks=detail,
        truth_probability=None,
        policy_version="baseline-1",
    )


def assess(claim, subject_key, object_key, dataset, origin_hash, references, accepted):
    checks = [claim.predicate]
    if claim.predicate == "HAS_ROLE_IN":
        checks.append("role")
    witnesses = {k: {} for k in checks}
    consulted = []
    unusable = False
    capped = len(references) > 100
    for rid, ref in references[:100]:
        if ref.dataset != dataset or origin_hash in ref.origin_hashes or not ref.independent:
            continue
        consulted.append(rid)
        if (
            not accepted
            or not subject_key
            or subject_key != ref.subject_key
            or not claim.event_date
            or not ref.valid_from
            <= claim.event_date
            <= (claim.event_end or claim.event_date)
            <= ref.valid_to
            or claim.modality == "unknown"
            or claim.negated is None
            or ref.modality != claim.modality
            or normalize(ref.attribution) != normalize(claim.attribution)
            or normalize(ref.context) != normalize(claim.context)
        ):
            unusable = True
            continue
        if claim.predicate == "CONTRACT_AMOUNT":
            if (
                not claim.currency
                or not claim.vat
                or ref.currency != claim.currency
                or ref.vat != claim.vat
                or claim.amount is None
                or ref.amount is None
            ):
                unusable = True
                continue
            # A different negated amount cannot establish a positive value.
            if claim.amount != ref.amount and (ref.negated or claim.negated):
                unusable = True
                continue
            agreement = claim.amount == ref.amount and ref.negated == claim.negated
        else:
            if not object_key or ref.object_key != object_key:
                unusable = True
                continue
            if claim.predicate == "HAS_ROLE_IN":
                if not claim.role or not ref.role or normalize(claim.role) != normalize(ref.role):
                    unusable = True
                    continue
                witnesses["role"][rid] = ref.negated == claim.negated
            agreement = ref.negated == claim.negated
        witnesses[claim.predicate][rid] = agreement
    if capped:
        witnesses = {k: {} for k in checks}
    return {
        **summarize(checks, witnesses, unusable or capped),
        "reference_ids": consulted,
        "semantic_review": "accepted" if accepted else "pending_or_rejected",
        "candidate_limit_reached": capped,
    }
