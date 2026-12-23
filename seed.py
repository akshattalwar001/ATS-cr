"""Seed demo data: 3 jobs, ~45 fake resumes. Usage: python seed.py

Deletes every job, candidate and uploaded resume first. Recruiter logins and the audit trail are always kept. When no
login exists yet, one is created with a random password that is printed once.
"""
import random
import secrets
import shutil

from sqlalchemy import func, select, text as sql_text

from app.db import Base, engine, SessionLocal
from app.models import Recruiter, Job, Candidate, Application, AuditLog
from app.main import hash_pw, UPLOAD_DIR
from app.pipeline import process_application

random.seed(7)

JOBS = [
    dict(title="Senior Python Developer", location="Remote",
         description="Build and scale backend services and APIs for our hiring platform.",
         required_skills=["python", "sql", "git", "docker"], nice_skills=["aws", "kubernetes", "react"],
         min_years=4, education_level="bachelor", knockouts=["work permit"]),
    dict(title="Technical Recruiter", location="Hybrid",
         description="Own full-cycle recruiting for engineering and product roles.",
         required_skills=["recruiting", "communication", "excel"], nice_skills=["sales", "marketing"],
         min_years=2, education_level="", knockouts=[]),
    dict(title="UX Designer", location="Remote",
         description="Design intuitive product experiences from research to polished UI.",
         required_skills=["figma", "ux", "communication"], nice_skills=["react", "marketing"],
         min_years=3, education_level="bachelor", knockouts=[]),
]

FIRST = ["Aarav", "Maya", "Liam", "Sofia", "Noah", "Priya", "Ethan", "Zara", "Lucas", "Ana", "Omar", "Chen",
         "Ivy", "Raj", "Elena", "Tom", "Nia", "Kofi", "Mei", "Diego"]
LAST = ["Sharma", "Garcia", "Kim", "Okafor", "Smith", "Patel", "Rossi", "Nguyen", "Brown", "Silva"]

POOLS = {
    "Senior Python Developer": (["python", "sql", "git", "docker"], ["aws", "kubernetes", "react", "javascript", "java"]),
    "Technical Recruiter": (["recruiting", "communication", "excel"], ["sales", "marketing", "accounting"]),
    "UX Designer": (["figma", "ux", "communication"], ["react", "marketing", "javascript"]),
}
EDU = ["", "B.Sc. in Computer Science", "Bachelor of Arts", "M.Sc. in Engineering", "MBA", "PhD in Informatics"]


def resume_text(name, email, phone, core, extra, years, edu, permit):
    end = 2025
    start = end - years
    skills = ", ".join(core + extra)
    lines = [name, f"{email} | {phone}", "",
             "SUMMARY", f"Professional with experience in {skills}.", "",
             "EXPERIENCE", f"Company A, {start} - {start + years // 2 if years else end}",
             f"Company B, {start + years // 2 if years else end} - Present" if years else "", "",
             "EDUCATION", edu or "Self-taught", "", "SKILLS", skills]
    if permit:
        lines += ["", "Authorization: I hold a valid work permit."]
    lines += ["", "Gender: Female", "Age: 29"] if random.random() < 0.3 else []
    return "\n".join(l for l in lines if l is not None)


def write_file(text, kind, stem):
    path = UPLOAD_DIR / f"{stem}.{kind}"
    if kind == "txt":
        path.write_text(text)
    elif kind == "docx":
        import docx
        d = docx.Document()
        for line in text.split("\n"):
            d.add_paragraph(line)
        d.save(path)
    else:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        c = canvas.Canvas(str(path), pagesize=A4)
        y = 800
        for line in text.split("\n"):
            c.drawString(50, y, line)
            y -= 16
        c.save()
    return path


KEEP = {"recruiters", "audit_log"}


def _reset_tables() -> int:
    """Empty every table except KEEP. Returns the first application id to use: ids are never reused, so kept audit
    entries can't appear on a new candidate's page."""
    with SessionLocal() as db:
        first = max(db.scalar(select(func.max(AuditLog.application_id))) or 0,
                    db.scalar(select(func.max(Application.id))) or 0) + 1
    Base.metadata.drop_all(engine, tables=[t for t in Base.metadata.sorted_tables if t.name not in KEEP])
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(sql_text(f"ALTER SEQUENCE applications_id_seq RESTART WITH {int(first)}"))
    return first


def main():
    first_id = _reset_tables()
    if UPLOAD_DIR.exists():
        shutil.rmtree(UPLOAD_DIR)
    UPLOAD_DIR.mkdir()
    db = SessionLocal()
    login = ""
    if not db.scalar(select(func.count()).select_from(Recruiter)):
        password = secrets.token_urlsafe(12)
        db.add(Recruiter(email="recruiter@example.com", password_hash=hash_pw(password)))
        login = f"Recruiter login created: recruiter@example.com / {password}  (shown once)"
    jobs = [Job(**j) for j in JOBS]
    db.add_all(jobs)
    db.commit()

    ids, n = [], 0
    for job in jobs:
        req, pool = POOLS[job.title]
        for i in range(15):
            n += 1
            quality = random.choice(["strong", "strong", "mid", "mid", "weak"])
            name = f"{random.choice(FIRST)} {random.choice(LAST)}"
            email = f"cand{n}@example.com"
            phone = f"+1 555 01{n:02d} 4{n:03d}"
            if quality == "strong":
                core, years, edu = req, random.randint(job.min_years, 12) or 1, random.choice(EDU[1:])
            elif quality == "mid":
                core, years, edu = req[:-1], random.randint(1, int(job.min_years) + 2), random.choice(EDU)
            else:
                core, years, edu = req[:1] if random.random() < .5 else [], random.randint(0, 2), EDU[0]
            extra = random.sample(pool, random.randint(0, 3))
            permit = random.random() > 0.15
            kind = random.choice(["pdf", "pdf", "docx", "txt"])
            text = resume_text(name, email, phone, list(core), extra, int(years), edu, permit)
            path = write_file(text, kind, f"seed{n}")
            cand = Candidate(name=name, email=email, phone=phone, consent=True)
            db.add(cand)
            db.flush()
            app = Application(job_id=job.id, candidate_id=cand.id, resume_path=str(path))
            if not ids and engine.dialect.name != "postgresql":
                app.id = first_id        # later ids follow on from this one
            db.add(app)
            db.flush()
            ids.append(app.id)
    # Demo cases for resume integrity screening (shown on the dashboard as automated rejections).
    first_job = jobs[0]
    demo = [
        ("Overlap Demo", "screen1@example.com", "+1 555 0301 0001", "two full-time roles at once (not flagged)",
         ["Senior Engineer, Acme  Jan 2020 - Present", "Lead Developer, Beta  Jun 2020 - Dec 2021"]),
        ("Genuine Contractor", "screen2@example.com", "+1 555 0302 0002", "contractor with overlapping contracts (not flagged)",
         ["Software Engineer, Acme  Jan 2019 - Mar 2022", "Contract Developer (contract), Beta  Jun 2020 - Dec 2020"]),
        ("Career Break", "screen3@example.com", "+1 555 0303 0003", "gap between roles (not flagged)",
         ["Software Engineer, Acme  Jan 2015 - Dec 2017", "Senior Software Engineer, Beta  Jan 2021 - Present"]),
    ]
    demo += [
        ("Strong Clean", "screen4@example.com", "+1 555 0304 0004", "strong and clean: shortlisted by the system",
         ["Senior Software Engineer, Acme  Jan 2016 - Present"]),
    ]
    for name, email, phone, note, roles in demo:
        body = "\n".join([name, f"{email} | {phone}", "", "SUMMARY",
                         "Backend engineer building services in python and sql with docker and git. " * 3,
                         "", "EXPERIENCE", *roles, "", "EDUCATION", "B.Sc. in Computer Science", "",
                         "SKILLS", "python, sql, git, docker", "", "Authorization: I hold a valid work permit."])
        path = write_file(body, "txt", f"screen-{email.split('@')[0]}")
        cand = Candidate(name=name, email=email, phone=phone, consent=True)
        db.add(cand)
        db.flush()
        app = Application(job_id=first_job.id, candidate_id=cand.id, resume_path=str(path), notes=f"Demo: {note}")
        db.add(app)
        db.flush()
        ids.append(app.id)
    db.commit()
    db.close()
    for aid in ids:
        process_application(aid)
    print(f"Seeded {len(jobs)} jobs and {len(ids)} applications.")
    if login:
        print(login)


if __name__ == "__main__":
    main()
