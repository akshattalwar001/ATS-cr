"""specs/013: two levels only. A part is a single skill; nothing can nest. Offline."""
import json
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402

from app import skill_library as lib  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import AuditLog, CompositeSkill  # noqa: E402

Base.metadata.create_all(engine)


def _e(**skills):
    return {k: {"name": k, "alt_names": [], "components": v} for k, v in skills.items()}


def test_chain_self_reference_and_alias_are_problems():
    assert lib.check_two_levels(_e(cloud=["gcp"], gcp=["bigquery"]))
    assert lib.check_two_levels(_e(cloud=["cloud"]))
    data = _e(cloud=["google"], gcp=["bigquery"])
    data["gcp"]["alt_names"] = ["google"]
    assert lib.check_two_levels(data)


def test_shared_parts_are_fine_and_old_problems_do_not_block():
    assert lib.check_two_levels(_e(a=["x"], b=["x"], x=[])) == []
    before = _e(cloud=["gcp"], gcp=["bigquery"], figma=[])
    after = {**before, "figma": {"name": "figma", "alt_names": [], "components": ["prototyping"]}}
    assert lib.new_problems(before, after, "figma") == []


def test_edit_that_would_nest_is_refused_and_audited():
    with SessionLocal() as db:
        lib.seed_if_empty(db)
        db.add(CompositeSkill(key="lv inner", name="Inner", alt_names=[], components=["a"], source="job"))
        db.add(CompositeSkill(key="lv outer", name="Outer", alt_names=[], components=[], source="job"))
        db.commit()
        with pytest.raises(ValueError, match="has its own parts"):
            lib.update(db, "lv outer", "Outer", [], ["lv inner"], actor="rec@x.com")
        db.commit()
        assert db.query(CompositeSkill).filter_by(key="lv outer").one().components == []
        assert db.query(AuditLog).filter_by(action="skill_change_refused").count() >= 1
        with pytest.raises(ValueError):
            lib.merge(db, "lv outer", "lv outer", actor="rec@x.com")
        db.rollback()


def test_the_shipped_seed_has_no_chains():
    data = json.loads(lib.SEED.read_text(encoding="utf-8"))["skills"]
    assert lib.check_two_levels({s["key"]: s for s in data}) == []
