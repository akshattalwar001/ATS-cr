import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import random  # noqa: E402
import time  # noqa: E402

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Application, Candidate, Job  # noqa: E402
from app.screening import duplicates  # noqa: E402

from screening_fixtures import VOCAB, filler, resume_text  # noqa: E402
from test_screening_flow import CLEAN, get, kinds, make_app, setup_module as _flow_setup  # noqa: E402


def setup_module():
    _flow_setup()


def _paraphrase(text: str, seed: int, rate: float = 0.04) -> str:
    """Swap a few words, as a resume farm lightly rewrites a copied history."""
    rng = random.Random(seed)
    return " ".join(rng.choice(VOCAB) if rng.random() < rate else w for w in text.split(" "))


def test_person_key_normalises_case_and_plus_tags():
    assert duplicates.person_key("Pat.Lee+jobs@Example.COM") == "pat.lee@example.com"
    assert duplicates.person_key("nobody") == "nobody"


def test_shingle_hashes_are_deterministic_and_capped():
    t = filler("sh", 300)
    h = duplicates.shingle_hashes(t)
    assert h == duplicates.shingle_hashes(t) and len(h) == len(set(h)) and len(h) <= duplicates.MAX_SHINGLES
    assert len(duplicates.shingle_hashes(filler("sh2", 6000))) == duplicates.MAX_SHINGLES
    assert duplicates.shingle_hashes("[REDACTED] a b") == []


def test_paraphrased_copy_from_another_person_is_linked_both_ways_and_both_rejected():
    base = filler("dup-base", 160)
    first = make_app(resume_text("dup1", CLEAN, [base]), email="first.person@example.com", name="First Person")
    assert get(first).status == "new" and kinds(first) == []
    second = make_app(resume_text("dup1", CLEAN, [_paraphrase(base, 1)]), email="second.person@example.com", name="Second Person")
    a1, a2 = get(first), get(second)
    assert kinds(second) == ["duplicate"] and kinds(first) == ["duplicate"]
    assert a2.findings[0].related_application_id == first and a1.findings[0].related_application_id == second
    assert a2.findings[0].evidence["similarity"] >= 0.5 and a2.findings[0].factual
    # both candidates are rejected automatically (the earlier one through its mirror finding)
    assert (a1.status, a1.decision_source) == ("rejected", "screening")
    assert (a2.status, a2.decision_source) == ("rejected", "screening")


def test_earlier_application_with_a_human_decision_keeps_it():
    base = filler("dup-keep", 160)
    first = make_app(resume_text("dup2", CLEAN, [base]), email="kept.person@example.com", name="Kept Person")
    with SessionLocal() as db:
        a = db.get(Application, first)
        a.status, a.decided_by_human, a.decision_source = "shortlisted", True, "recruiter"
        db.commit()
    make_app(resume_text("dup2", CLEAN, [_paraphrase(base, 2)]), email="copier@example.com", name="Copier Person")
    a1 = get(first)
    assert a1.status == "shortlisted" and kinds(first) == ["duplicate"]


def test_unrelated_resumes_with_the_same_skills_are_not_flagged():
    a = make_app(resume_text("dup3", CLEAN, [filler("unrelated-a", 160)]), email="un.a@example.com")
    b = make_app(resume_text("dup3b", CLEAN, [filler("unrelated-b", 160)]), email="un.b@example.com")
    assert kinds(a) == [] and kinds(b) == []


def test_the_same_person_applying_to_two_jobs_is_never_flagged():
    base = filler("dup-self", 160)
    text = resume_text("dup4", CLEAN, [base])
    first = make_app(text, email="same.person@example.com")
    again = make_app(text, email="Same.Person+jobs@example.com")  # same person_key, new candidate row
    assert kinds(first) == [] and kinds(again) == []
    assert get(again).status == "new"


def test_shared_phone_between_different_people_flags_both():
    a = make_app(resume_text("ph1", CLEAN), email="phone.one@example.com", name="Phone One", phone="+1 (415) 555-0199")
    b = make_app(resume_text("ph2", CLEAN), email="phone.two@example.com", name="Phone Two", phone="415.555.0199")
    fa, fb = get(a).findings, get(b).findings
    assert [f.kind for f in fa] == ["shared_contact"] and fa[0].evidence == {"field": "phone"} and fa[0].related_application_id == b
    assert [f.kind for f in fb] == ["shared_contact"] and fb[0].related_application_id == a
    assert "415" not in fa[0].summary and "0199" not in fa[0].summary  # the number itself is not repeated
    assert get(a).status == "new" and get(b).status == "new"      # a note to check, never a rejection (specs/016)


def test_same_email_with_a_different_name_is_flagged_but_different_numbers_are_not():
    a = make_app(resume_text("em1", CLEAN), email="shared.mail@example.com", name="Alice Anders", phone="+1 202 555 0111")
    b = make_app(resume_text("em2", CLEAN), email="Shared.Mail+x@example.com", name="Robert Brown", phone="+1 202 555 0122")
    assert kinds(a) == ["shared_contact"] and kinds(b) == ["shared_contact"]
    assert get(a).findings[0].evidence == {"field": "email"}
    c = make_app(resume_text("em3", CLEAN), email="distinct@example.com", name="Carol Clark", phone="+1 202 555 0133")
    assert kinds(c) == []


def test_duplicate_detection_meets_the_calibration_targets():
    """SC-002: at least 90% of paraphrased pairs found, at most 5% of unrelated pairs flagged."""
    found, pairs = 0, 12
    for i in range(pairs):
        base = filler(f"cal-base-{i}", 150)
        make_app(resume_text(f"cal-a{i}", CLEAN, [base]), email=f"cal.a{i}@example.com", name=f"Cal A{i}")
        y = make_app(resume_text(f"cal-a{i}", CLEAN, [_paraphrase(base, i, 0.05)]), email=f"cal.b{i}@example.com", name=f"Cal B{i}")
        found += 1 if kinds(y) == ["duplicate"] else 0
    assert found / pairs >= 0.9
    unrelated = [make_app(resume_text(f"cal-u{i}", CLEAN, [filler(f"cal-un-{i}", 150)]), email=f"cal.u{i}@example.com")
                 for i in range(12)]
    assert sum(1 for u in unrelated if kinds(u)) / len(unrelated) <= 0.05


def test_scan_stays_fast_with_thousands_of_stored_applications():
    with SessionLocal() as db:
        job = db.scalar(select(Job))
        cand = Candidate(name="Bulk", email="bulk@example.com", consent=True)
        db.add(cand)
        db.flush()
        rng = random.Random(7)
        for i in range(5000):
            db.add(Application(job_id=job.id, candidate_id=cand.id, resume_path="x.txt", person_key=f"bulk{i}@x.com",
                               shingles=[rng.getrandbits(52) for _ in range(300)]))
        db.commit()
        probe = db.scalar(select(Application).where(Application.person_key == "bulk0@x.com"))
        probe.person_key = "probe@x.com"
        db.flush()
        hashes = duplicates.shingle_hashes(filler("speed", 300))
        t = time.perf_counter()
        duplicates.find(db, probe, hashes)
        assert time.perf_counter() - t < 2.0  # plan target: under 2 seconds for 5,000 applications
        db.rollback()
        db.query(Application).filter(Application.person_key.like("bulk%@x.com")).delete(synchronize_session=False)
        db.commit()
