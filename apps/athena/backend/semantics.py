"""Conservative Romanian sentence patterns for automatic semantic qualification, policy ro-1."""

import re
from decimal import Decimal

from .scoring import normalize


def entity_pattern(label, identifier):
    name = re.escape(normalize(label))
    if identifier:
        name += r"(?:\s*\(" + re.escape(normalize(identifier)) + r"\))?"
    return name


def verified_sentence(claim, subject, object_label, subject_key, object_key):
    # Cover only an entire declarative sentence; surrounding attributions and ambiguous clauses
    # require human review. Event times invented outside the quote cannot qualify automatically.
    if claim.attribution or claim.context or claim.event_end or claim.negated is None:
        return False
    if not subject or not subject_key or (claim.object and not object_key):
        return False
    quote = normalize(claim.quote)
    prefix = ""
    if claim.event_date:
        prefix = r"(?:la |în data de )" + re.escape(claim.event_date.isoformat()) + r",? "
    subject_pattern = entity_pattern(subject, subject_key)
    target = entity_pattern(object_label, object_key) if object_label else ""
    negative = "nu " if claim.negated else ""
    if claim.predicate == "SIGNED_CONTRACT" and claim.modality in ("realized", "planned"):
        verb = "a semnat" if claim.modality == "realized" else "va semna"
        relation = negative + verb + " " + target
    elif claim.modality != "realized":
        return False
    elif claim.predicate == "HAS_ROLE_IN" and claim.role:
        relation = negative + "este " + re.escape(normalize(claim.role)) + r" (?:la|în) " + target
    elif (
        claim.predicate == "CONTRACT_AMOUNT"
        and claim.amount is not None
        and claim.currency
        and claim.vat
    ):
        vat = "inclus" if claim.vat == "included" else "exclus"
        relation = (
            negative
            + r"are valoarea (?:de )?(?P<value>\d+(?:[.,]\d+)?) "
            + re.escape(claim.currency.lower())
            + ",? tva "
            + vat
        )
    else:
        verbs = {
            "HEADQUARTERED_IN": "are sediul în",
            "CONTRACT_AUTHORITY": "are ca autoritate contractantă",
            "CONTRACT_BENEFICIARY": "are ca beneficiar",
            "PROJECT_LOCATION": "se desfășoară în",
        }
        verb = verbs.get(claim.predicate)
        if not verb:
            return False
        relation = negative + verb + " " + target
    match = re.fullmatch(prefix + subject_pattern + " " + relation + r"[.!]?", quote)
    if not match:
        return False
    return (
        "value" not in match.groupdict()
        or Decimal(match["value"].replace(",", ".")) == claim.amount
    )
