"""Shared composite-skill library and gate 1 (specs/012 US2, FR-001 to FR-006). Claude is faked; offline."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import skill_library as lib  # noqa: E402
from app.claude_client import ClaudeError  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app, hash_pw  # noqa: E402
from app.models import AuditLog, CompositeSkill, Job, Recruiter  # noqa: E402

Base.metadata.create_all(engine)


def test_seed_loads_once_with_esco_entries():
    with SessionLocal() as db:
        lib.seed_if_empty(db)
        db.commit()
        n = db.query(CompositeSkill).count()
        assert n >= 50 and lib.seed_if_empty(db) == 0
        assert db.query(CompositeSkill).filter(CompositeSkill.esco_uri != "").count() >= 30


def test_lookup_by_alternative_name():
    with SessionLocal() as db:
        assert lib.lookup(db, "K8s").key == "kubernetes"      # alternative name from the seed
        assert lib.lookup(db, "JS").key == "javascript"
        assert lib.lookup(db, "Underwater basket weaving") is None


def test_normalize_known_names_without_ai(fake_claude):
    with SessionLocal() as db:   # entries that already have components need no AI call
        assert lib.normalize(db, ["AWS", "Amazon Web Services", "k8s", "AWS"]) == ["aws", "kubernetes"]
    assert fake_claude.calls == []


def test_seed_names_fold_like_the_app_and_have_one_owner():
    import json
    data = json.loads(lib.SEED.read_text(encoding="utf-8"))["skills"]
    keys = {s["key"] for s in data}
    owners = {}
    for s in data:
        assert lib.fold(s["key"]) == s["key"]
        for a in s["alt_names"]:
            assert lib.fold(a) == a and a not in keys and a != s["key"]
            owners.setdefault(a, []).append(s["key"])
    assert {a: k for a, k in owners.items() if len(k) > 1} == {}
    with SessionLocal() as db:
        assert lib.lookup(db, "Node.js").key == "node" and lib.lookup(db, "React.js").key == "react"
        assert lib.lookup(db, "Postgres").key == lib.lookup(db, "PostgreSQL").key == "postgresql"
        assert lib.lookup(db, "Amazon Web Services").key == "aws"


def test_seed_has_no_wrong_esco_concepts():
    with SessionLocal() as db:
        for name in ("Contact talent agents", "remove rust", "types of spring", "react to emergency situations "
                     "appropriately", "promote balance between rest and activity"):
            assert lib.lookup(db, name) is None, name
        agile = db.query(CompositeSkill).filter_by(key="agile").one()
        assert not {"waterfall development", "prince2 project management", "devops"} & set(agile.components)
        assert "scrum" in agile.components
        pm = db.query(CompositeSkill).filter_by(key="product management").one()
        assert "forecast products demand" not in pm.components
        assert db.query(CompositeSkill).filter_by(key="rust").one().esco_uri == ""
        assert db.query(CompositeSkill).filter_by(key="salesforce").one().components


def test_unknown_name_becomes_a_new_composite(fake_claude):
    fake_claude.answers["skill_normalize"] = {"skills": [{"raw": "Salesforce admin, Flows", "existing_key": "",
        "new_name": "Salesforce CRM", "new_alt_names": ["sfdc"],
        "new_components": ["Salesforce Flow", "Salesforce access management", "Salesforce administration"]}]}
    with SessionLocal() as db:
        keys = lib.normalize(db, ["Salesforce admin, Flows"])
        db.commit()
        c = db.query(CompositeSkill).filter_by(key="salesforce crm").one()
        assert keys == ["salesforce crm"] and not c.reviewed and c.source == "job"
        assert "salesforce flow" in c.components and "sfdc" in c.alt_names
        assert db.query(AuditLog).filter_by(action="skills_normalized").count() >= 1


def test_ai_can_map_to_an_existing_entry(fake_claude):
    fake_claude.answers["skill_normalize"] = {"skills": [{"raw": "Pythonic scripting", "existing_key": "python",
        "new_name": "", "new_alt_names": [], "new_components": []}]}
    with SessionLocal() as db:
        assert lib.normalize(db, ["Pythonic scripting"]) == ["python"]
        db.commit()
        assert "pythonic scripting" in db.query(CompositeSkill).filter_by(key="python").one().alt_names


def test_ai_failure_keeps_names_as_typed(fake_claude):
    fake_claude.answers["skill_normalize"] = ClaudeError("down", "failed")
    with SessionLocal() as db:
        assert lib.normalize(db, ["Quantum Widgetry"]) == ["quantum widgetry"]
        assert db.query(CompositeSkill).filter_by(key="quantum widgetry").first() is None


def test_merge_rewrites_jobs_and_remove_keeps_names():
    with SessionLocal() as db:
        db.add(CompositeSkill(key="k8s ops", name="K8s ops", alt_names=["k8 ops"], components=["helm"], source="job",
                              reviewed=False))
        job = Job(title="Merge Job", required_skills=["k8s ops", "python"], nice_skills=["k8s ops"])
        db.add(job)
        db.commit()
        lib.merge(db, "kubernetes", "k8s ops", actor="rec@x.com")
        db.commit()
        db.refresh(job)
        assert job.required_skills == ["kubernetes", "python"] and job.nice_skills == ["kubernetes"]
        k = db.query(CompositeSkill).filter_by(key="kubernetes").one()
        assert "k8s ops" in k.alt_names and "helm" in k.components
        lib.remove(db, "kubernetes", actor="rec@x.com")
        db.commit()
        db.refresh(job)
        assert job.required_skills == ["kubernetes", "python"]           # jobs keep the name
        assert {a.action for a in db.query(AuditLog).filter(AuditLog.actor == "rec@x.com")} >= \
            {"skill_library_merged", "skill_library_removed"}


def test_merge_into_itself_is_refused():
    with SessionLocal() as db:
        with pytest.raises(ValueError):
            lib.merge(db, "python", "Python", actor="rec@x.com")
        db.rollback()
        assert db.query(CompositeSkill).filter_by(key="python").one()


def test_merge_never_puts_the_kept_key_in_its_own_alt_names():
    with SessionLocal() as db:
        db.add(CompositeSkill(key="keep me", name="Keep", alt_names=["km"], components=[], source="job"))
        db.add(CompositeSkill(key="drop me", name="Drop", alt_names=["keep me", "dm"], components=[], source="job"))
        db.commit()
        lib.merge(db, "keep me", "drop me", actor="rec@x.com")
        db.commit()
        k = db.query(CompositeSkill).filter_by(key="keep me").one()
        assert "keep me" not in k.alt_names and {"km", "dm", "drop me"} <= set(k.alt_names)


def test_shared_alt_name_goes_to_the_oldest_skill_whatever_the_row_order():
    with SessionLocal() as db:
        first = CompositeSkill(key="zz first", name="First", alt_names=["zz shared"], components=["a"], source="job")
        db.add(first)
        db.flush()
        db.add(CompositeSkill(key="zz second", name="Second", alt_names=["zz shared"], components=["b"],
                              source="job"))
        db.commit()
        assert lib._index(db)["zz shared"] == "zz first"
        first.name = "First (edited)"          # an update must not change precedence
        db.commit()
        assert lib._index(db)["zz shared"] == "zz first"
        assert lib.lookup(db, "ZZ Shared").key == "zz first"


def test_ai_cannot_steal_an_alt_name_or_duplicate_a_skill(fake_claude):
    fake_claude.answers["skill_normalize"] = {"skills": [
        {"raw": "Postgre SQL server", "existing_key": "postgres", "new_name": "", "new_alt_names": [],
         "new_components": []},                                     # an alt name given as the key
        {"raw": "PG database", "existing_key": "", "new_name": "Postgres", "new_alt_names": [],
         "new_components": []},                                     # a "new" skill the library already holds
        {"raw": "Helmfile ops", "existing_key": "", "new_name": "Helmfile", "new_alt_names": ["Amazon Web Services", "helmfiles"],
         "new_components": ["helm"]}]}
    with SessionLocal() as db:
        keys = lib.normalize(db, ["Postgre SQL server", "PG database", "Helmfile ops"])
        db.commit()
        assert keys == ["postgresql", "helmfile"]
        assert db.query(CompositeSkill).filter_by(key="postgres").first() is None
        h = db.query(CompositeSkill).filter_by(key="helmfile").one()
        assert "amazon web services" not in h.alt_names and "helmfiles" in h.alt_names
        assert lib.lookup(db, "Amazon Web Services").key == "aws"
        assert {"postgre sql server", "pg database"} <= set(db.query(CompositeSkill).filter_by(
            key="postgresql").one().alt_names)


def test_empty_seed_entry_gets_components_once(fake_claude):
    fake_claude.answers["skill_normalize"] = {"skills": [{"raw": "redis", "existing_key": "redis", "new_name": "",
        "new_alt_names": [], "new_components": ["Redis Streams", "Redis clustering"]}]}
    with SessionLocal() as db:
        assert lib.normalize(db, ["Redis"]) == ["redis"]
        db.commit()
        r = db.query(CompositeSkill).filter_by(key="redis").one()
        assert r.components == ["redis streams", "redis clustering"] and not r.reviewed
    assert "redis" in fake_claude.calls[-1]["prompt"]
    n = len(fake_claude.calls)
    with SessionLocal() as db:
        assert lib.normalize(db, ["Redis"]) == ["redis"]
    assert len(fake_claude.calls) == n                                # never asked again


def test_normalize_fields_makes_one_call_for_a_whole_job(fake_claude):
    fake_claude.answers["skill_normalize"] = {"skills": []}
    with SessionLocal() as db:
        out = lib.normalize_fields(db, {"required": ["Kafka", "Gizmo Craft"], "nice": ["Snowflake"],
                                        "knockouts": ["Doohickey ops"]})
    assert out == {"required": ["kafka", "gizmo craft"], "nice": ["snowflake"], "knockouts": ["doohickey ops"]}
    assert len(fake_claude.calls) == 1


def test_no_write_lock_during_the_ai_call_and_a_clashing_insert_never_raises(fake_claude):
    def answer(prompt, schema):
        # Another save adds the same new skill while this one waits on the AI. It can commit only because
        # normalize has written nothing yet.
        with SessionLocal() as other:
            other.add(CompositeSkill(key="quantum flux", name="Quantum flux", alt_names=[], components=["x"],
                                     source="job", reviewed=False))
            other.commit()
        return {"skills": [{"raw": "Quantum Flux work", "existing_key": "", "new_name": "Quantum Flux",
                            "new_alt_names": [], "new_components": ["y"]}]}
    fake_claude.answers["skill_normalize"] = answer
    with SessionLocal() as db:
        job = db.query(Job).first() or Job(title="Lock Job")
        job.title = job.title                   # the caller may hold unflushed changes
        assert lib.normalize(db, ["Quantum Flux work"]) == ["quantum flux"]
        db.commit()                             # the session is still usable
        assert db.query(CompositeSkill).filter_by(key="quantum flux").count() == 1


def test_normalize_never_raises(fake_claude, monkeypatch):
    long = "Very long skill " + "x" * 300
    fake_claude.answers["skill_normalize"] = {"skills": [{"raw": long, "existing_key": "", "new_name": long,
                                                          "new_alt_names": [], "new_components": []}]}
    with SessionLocal() as db:
        [key] = lib.normalize(db, [long])
        db.commit()
        assert len(key) <= 120 and db.query(CompositeSkill).filter_by(key=key).one()
    monkeypatch.setattr(lib, "_rows", lambda db: (_ for _ in ()).throw(RuntimeError("db down")))
    with SessionLocal() as db:
        assert lib.normalize(db, ["Python", "C++", ""]) == ["python", "c++"]


@pytest.fixture
def recruiter():
    with SessionLocal() as db:
        if not db.query(Recruiter).filter_by(email="lib@x.com").first():
            db.add(Recruiter(email="lib@x.com", password_hash=hash_pw("pw")))
            db.commit()
    c = TestClient(app)
    c.post("/recruiter/login", data={"email": "lib@x.com", "password": "pw"}, follow_redirects=False)
    return c


def test_library_page_search_edit_and_job_save_normalises(recruiter, fake_claude):
    page = recruiter.get("/recruiter/skills?q=sql").text
    assert "Skill library" in page and "postgresql" in page
    r = recruiter.post("/recruiter/skills/sql", data={"name": "SQL", "alt_names": "postgres, mysql",
                                                      "components": "query tuning, joins"}, follow_redirects=False)
    assert r.status_code == 303 and "saved" in r.headers["location"]
    with SessionLocal() as db:
        c = db.query(CompositeSkill).filter_by(key="sql").one()
        assert c.components == ["query tuning", "joins"] and c.reviewed
    form = {"job_id": "0", "title": "Normalised Job", "required_skills": "Python, SQL", "nice_skills": "",
            "knockouts": "", "min_years": "2", "education_level": "", "shortlist_threshold": "70",
            "reject_threshold": "35", "is_open": "on", "interview_difficulty": "medium"}
    assert recruiter.post("/recruiter/jobs/save", data=form, follow_redirects=False).status_code == 303
    with SessionLocal() as db:
        job = db.query(Job).filter_by(title="Normalised Job").one()
        assert job.required_skills == ["python", "sql"] and job.threshold_review_due is False
    edit = recruiter.get(f"/recruiter/jobs/{job.id}/edit").text
    assert "Skills as matched" in edit and "query tuning" in edit
