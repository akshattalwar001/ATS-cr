import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/up"

import pytest  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Application, Candidate, Job  # noqa: E402
from app.parser import extract_text  # noqa: E402
from app.pipeline import process_application  # noqa: E402
from app.screening import document  # noqa: E402

from screening_fixtures import filler, make_docx, make_pdf, resume_text  # noqa: E402

VISIBLE = resume_text("doc", ["Software Engineer, Acme  Jan 2020 - Present"]).splitlines()
KEYWORDS = "python kubernetes docker terraform react aws"
Base.metadata.create_all(engine)   # this file never starts the app, which is what normally creates the tables


@pytest.mark.parametrize("method", ["white", "gray_white", "cmyk_white", "tiny", "off_page"])
def test_pdf_hidden_text_is_found_and_removed_from_visible_text(tmp_path, method):
    f = make_pdf(tmp_path / "r.pdf", VISIBLE, hidden=[(KEYWORDS, method)])
    rep = document.inspect(str(f))
    assert len(rep.hidden) == 1 and rep.hidden[0].kind == "hidden_text" and rep.hidden[0].factual
    assert rep.hidden[0].evidence["words"] == 6 and "kubernetes" in rep.hidden[0].evidence["sample"]
    assert "kubernetes" not in rep.visible_text and "Software Engineer" in rep.visible_text
    assert extract_text(str(f)) == rep.visible_text


def test_hidden_text_under_three_words_is_ignored(tmp_path):
    f = make_pdf(tmp_path / "r.pdf", VISIBLE, hidden=[("python docker", "white")])
    assert document.inspect(str(f)).hidden == []


def test_clean_pdf_and_white_text_on_a_dark_box_are_not_hidden(tmp_path):
    f = make_pdf(tmp_path / "r.pdf", VISIBLE, dark_box_white_text="Senior Backend Engineer Cloud Platform Team")
    rep = document.inspect(str(f))
    assert rep.hidden == [] and "Senior Backend Engineer" in rep.visible_text
    assert rep.meta["author"] == "Test Author"


@pytest.mark.parametrize("method", ["white", "tiny", "hidden_flag"])
def test_docx_hidden_runs_are_found_and_removed(tmp_path, method):
    f = make_docx(tmp_path / "r.docx", VISIBLE, hidden=[(KEYWORDS, method)])
    rep = document.inspect(str(f))
    assert len(rep.hidden) == 1 and rep.hidden[0].evidence["method"] == method
    assert "kubernetes" not in rep.visible_text and "Software Engineer" in rep.visible_text
    assert rep.meta["author"] == "Test Author"


def test_clean_docx_text_is_unchanged(tmp_path):
    f = make_docx(tmp_path / "r.docx", VISIBLE)
    rep = document.inspect(str(f))
    assert rep.hidden == [] and rep.visible_text == "\n".join(VISIBLE)


def test_plain_text_has_no_document_checks(tmp_path):
    f = tmp_path / "r.txt"
    f.write_text("\n".join(VISIBLE), encoding="utf-8")
    rep = document.inspect(str(f))
    assert rep.hidden == [] and rep.meta == {} and rep.visible_text == "\n".join(VISIBLE)


def test_unsupported_type_still_raises(tmp_path):
    f = tmp_path / "r.exe"
    f.write_bytes(b"x")
    with pytest.raises(ValueError):
        document.inspect(str(f))


def _score(path, title):
    with SessionLocal() as db:
        job = Job(title=title, required_skills=["python", "kubernetes", "docker"], nice_skills=["terraform"], min_years=1,
                  auto_reject=True)
        cand = Candidate(name="Dana Doc", email=f"{title.replace(' ', '')}@example.com", consent=True)
        db.add_all([job, cand])
        db.flush()
        a = Application(job_id=job.id, candidate_id=cand.id, resume_path=str(path))
        db.add(a)
        db.commit()
        aid = a.id
    process_application(aid)
    with SessionLocal() as db:
        a = db.get(Application, aid)
        return a.score, a.breakdown, [f.kind for f in a.findings], a.status, a.doc_meta


def test_hidden_skills_do_not_change_the_score_and_the_file_is_rejected(tmp_path):
    visible = VISIBLE + [filler("doc-extra", 40)]
    clean = make_pdf(tmp_path / "clean.pdf", visible)
    stuffed = make_pdf(tmp_path / "stuffed.pdf", visible, hidden=[(KEYWORDS, "white")])
    s_clean, b_clean, k_clean, st_clean, _ = _score(clean, "Doc Job A")
    s_stuffed, b_stuffed, k_stuffed, st_stuffed, meta = _score(stuffed, "Doc Job B")
    assert s_clean == s_stuffed and b_clean.get("required_missing") == b_stuffed.get("required_missing")  # SC-003
    assert k_clean == [] and st_clean == "new"
    assert k_stuffed == ["hidden_text"] and st_stuffed == "rejected" and meta["author"] == "Test Author"
