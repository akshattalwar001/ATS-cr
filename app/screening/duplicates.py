"""Cross-applicant checks: near-identical work history and contact details shared by different people.

"Different people" means a different person_key (normalised email). One person applying to two
jobs is never flagged against themselves.
"""
import hashlib
import re

from sqlalchemy import select

from ..models import Application, Candidate
from .base import Finding

SHINGLE_WORDS = 5
MAX_SHINGLES = 2000
SIMILARITY_MIN = 0.50
SHARED_MIN = 40


def person_key(email: str) -> str:
    """Lower-case email with any +tag removed from the local part."""
    email = (email or "").strip().lower()
    if "@" not in email:
        return email
    local, domain = email.rsplit("@", 1)
    return f"{local.split('+', 1)[0]}@{domain}"


def _digits(phone: str) -> str:
    d = re.sub(r"\D", "", phone or "")
    return d[-10:] if len(d) >= 10 else ""


def _name_tokens(name: str) -> set:
    return {t for t in re.findall(r"[a-z]{2,}", (name or "").lower())}


def shingle_hashes(masked: str) -> list[int]:
    text = re.sub(r"\[redacted\]", " ", (masked or "").lower())
    words = re.findall(r"[a-z0-9+#]+", text)
    hashes = {int.from_bytes(hashlib.blake2b(" ".join(words[i:i + SHINGLE_WORDS]).encode(),
                                             digest_size=7).digest(), "big")
              for i in range(max(0, len(words) - SHINGLE_WORDS + 1))}
    return sorted(hashes)[:MAX_SHINGLES]


def find(db, app: Application, hashes: list[int]) -> list[Finding]:
    mine = set(hashes)
    if len(mine) < SHARED_MIN:
        return []
    out = []
    rows = db.execute(select(Application.id, Application.person_key, Application.candidate_id,
                             Application.shingles).where(Application.id != app.id)).all()
    for oid, okey, ocand, oshingles in rows:
        if not oshingles or ocand == app.candidate_id or (okey and okey == app.person_key):
            continue
        theirs = set(oshingles)
        shared = len(mine & theirs)
        if shared < SHARED_MIN:
            continue
        sim = shared / len(mine | theirs)
        if sim >= SIMILARITY_MIN:
            out.append(Finding(
                kind="duplicate",
                summary=f"Work history closely matches another application (#{oid}, {sim:.0%} of wording shared)",
                evidence={"similarity": round(sim, 3), "shared_shingles": shared},
                related_application_id=oid))
    return out


def shared_contacts(db, app: Application) -> list[Finding]:
    cand = app.candidate
    my_phone = _digits(cand.phone) or _digits((app.parsed or {}).get("phone", ""))
    my_tokens = _name_tokens(cand.name)
    out = []
    rows = db.execute(select(Application.id, Application.person_key, Application.candidate_id,
                             Candidate.phone, Candidate.name, Application.parsed)
                      .join(Candidate, Candidate.id == Application.candidate_id)
                      .where(Application.id != app.id)).all()
    for oid, okey, ocand, ophone, oname, oparsed in rows:
        if ocand == app.candidate_id:
            continue
        if okey and okey == app.person_key:
            if my_tokens and _name_tokens(oname) and not (my_tokens & _name_tokens(oname)):
                out.append(Finding(kind="shared_contact",
                                   summary=f"The same email address is used with a different name (application #{oid})",
                                   evidence={"field": "email"}, related_application_id=oid))
            continue
        if my_phone and my_phone in (_digits(ophone), _digits((oparsed or {}).get("phone", ""))):
            out.append(Finding(kind="shared_contact",
                               summary=f"The same phone number appears on another candidate's application (#{oid})",
                               evidence={"field": "phone"}, related_application_id=oid))
    return out
