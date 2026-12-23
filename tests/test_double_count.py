"""specs/013: a family listed with some of its parts counts only the rest; one line counts for one skill."""
import os
import tempfile
from datetime import date
from types import SimpleNamespace

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

from app import skill_library as lib  # noqa: E402
from app import skill_matching as sm  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import CompositeSkill  # noqa: E402

Base.metadata.create_all(engine)
LINE = "Built apex triggers for the sales team"


def setup_module():
    with SessionLocal() as db:
        lib.seed_if_empty(db)
        for key, parts in (("dc crm", ["dc code", "dc flow"]), ("dc code", []), ("dc flow", [])):
            if not db.query(CompositeSkill).filter_by(key=key).first():
                db.add(CompositeSkill(key=key, name=key, alt_names=[], components=parts, source="recruiter"))
        db.commit()


def _job(required, nice=(), knockouts=(), whole=()):
    return SimpleNamespace(title="Dev", description="", min_years=0, required_skills=list(required),
                           nice_skills=list(nice), knockouts=list(knockouts), whole_skills=list(whole))


def _composites(job):
    with SessionLocal() as db:
        return lib.job_composites(db, job)


def test_narrowing_across_lists_dropping_and_undo():
    c = _composites(_job(["dc crm"], nice=["dc code"]))["dc crm"]
    assert c["components"] == ["dc flow"] and c["listed_parts"] == ["dc code"] and not c["dropped"]
    assert _composites(_job(["dc crm", "dc code", "dc flow"]))["dc crm"]["dropped"]
    whole = _composites(_job(["dc crm", "dc code"], whole=["dc crm"]))["dc crm"]
    assert whole["components"] == ["dc code", "dc flow"] and whole["listed_parts"] == []
    assert _composites(_job(["dc crm"], knockouts=["dc code"]))["dc crm"]["listed_parts"] == []


def _answer(*skills):
    return sm.MatchOut.model_validate({"skills": [
        {"skill": k, "type": t, "component": comp, "quotes": [LINE], "inferred_from": []} for k, t, comp in skills],
        "roles": [], "outcomes": [], "signals": []})


def test_one_line_counts_for_the_part_not_the_family():
    job = _job(["dc crm", "dc code"])
    out = _answer(("dc crm", "components", "dc code"), ("dc code", "components", "apex triggers"))
    data = sm.build_match_data(out, job, LINE, date(2026, 12, 23), _composites(job))
    by = {s["skill"]: s for s in data["skills"]}
    assert by["dc code"]["type"] == "direct"                 # a single skill is never "through components"
    assert by["dc crm"]["type"] == "none" and by["dc crm"]["discard_reasons"] == ["counted for dc code"]
    assert data["narrowed"] == {"dc crm": ["dc code"]}
    voted = sm.combine([out, out, out], job, LINE, date(2026, 12, 23), _composites(job))
    assert {s["skill"]: s["type"] for s in voted["skills"]} == {"dc crm": "none", "dc code": "direct"}


def test_a_fully_listed_family_is_not_scored():
    job = _job(["dc crm", "dc code", "dc flow"])
    data = sm.keyword_match(job, "Skills: dc code, dc flow", composites=_composites(job))
    assert [s["skill"] for s in data["skills"]] == ["dc code", "dc flow"]
