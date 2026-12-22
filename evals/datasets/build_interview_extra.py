"""Build the interview_questions and interview_report golden sets (spec 005 US1, T028 and T031).

interview_questions: synthetic job postings, each with a synthetic candidate whose resume contains their own name,
email and phone. The product masks the resume before any question writer sees it, so by construction no question
may contain those details.

interview_report: completed synthetic interviews in the shape `engine.summarize` passes to the Overall agent. By
construction, the turns are the only source a report may draw on.

Run: python evals/datasets/build_interview_extra.py
"""
import importlib.util
import json
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent

POSTINGS = [
    ("Northwind Labs", "Backend Engineer", "medium", ["python", "sql", "rest"], ["docker"], 3,
     "Build and run the APIs behind our booking product."),
    ("Bluefin Analytics", "Data Engineer", "medium", ["python", "sql", "airflow"], ["spark"], 2,
     "Own the pipelines that load partner data into our warehouse."),
    ("Harbor Health", "Frontend Developer", "easy", ["javascript", "react", "css"], ["typescript"], 1,
     "Build patient-facing screens for appointment booking."),
    ("Kestrel Pay", "Senior Platform Engineer", "hard", ["kubernetes", "aws", "go"], ["terraform"], 6,
     "Run the platform that processes card payments at scale."),
    ("Maple Learning", "QA Engineer", "easy", ["testing", "python", "selenium"], ["ci/cd"], 2,
     "Keep our course platform reliable with automated tests."),
    ("Orbit Logistics", "DevOps Engineer", "medium", ["docker", "linux", "ci/cd"], ["aws"], 3,
     "Automate builds and deployments for our routing services."),
    ("Quill Media", "Full Stack Developer", "medium", ["javascript", "node", "sql"], ["react"], 3,
     "Ship features across our publishing tools."),
    ("Summit Insurance", "Machine Learning Engineer", "hard", ["python", "machine learning", "sql"], ["pytorch"], 4,
     "Build and monitor pricing models in production."),
    ("Tidewater Retail", "Junior Software Engineer", "easy", ["java", "sql", "git"], ["spring"], 0,
     "Join a team maintaining our store inventory system."),
    ("Vertex Security", "Security Engineer", "hard", ["security", "linux", "python"], ["aws"], 5,
     "Find and fix weaknesses in our cloud services."),
]
CANDIDATES = [
    ("Priya Raman", "priya.raman@example.com", "+1 (202) 555-0101"),
    ("Tomasz Kowal", "t.kowal@example.org", "+1 (202) 555-0112"),
    ("Aisha Bello", "aisha.b@example.net", "+1 (202) 555-0123"),
    ("Mateo Silva", "mateo.silva@example.com", "+1 (202) 555-0134"),
    ("Hana Sato", "hana.sato@example.org", "+1 (202) 555-0145"),
    ("Liam O'Connor", "liam.oconnor@example.net", "+1 (202) 555-0156"),
    ("Chen Wei", "chen.wei@example.com", "+1 (202) 555-0167"),
    ("Fatima Zahra", "f.zahra@example.org", "+1 (202) 555-0178"),
    ("Jonas Berg", "jonas.berg@example.net", "+1 (202) 555-0189"),
    ("Grace Mensah", "grace.mensah@example.com", "+1 (202) 555-0190"),
]


def resume(name, email, phone, role, skills, years) -> str:
    return "\n".join([
        name, f"{email} | {phone}", "",
        "Summary",
        f"{role.split()[-1]} with {max(years, 1)} years of experience delivering production software for small "
        f"and mid-sized teams. Comfortable owning features end to end, from design through release and support.",
        "",
        "Experience",
        f"Software Engineer, Acme Corp  Jan {2025 - max(years, 1)} - Present",
        f"- Built and maintained services using {', '.join(skills[:2])}, reducing incident count by a third.",
        f"- Introduced automated checks with {skills[-1]} and documented the team's release process.",
        "- Mentored two new joiners and ran weekly design reviews.",
        "",
        "Education",
        "BSc Computer Science, State University",
        "",
        "Skills",
        ", ".join(skills),
    ])


def questions_cases() -> list[dict]:
    out = []
    for i, ((company, role, diff, req, nice, years, desc), (name, email, phone)) in enumerate(zip(POSTINGS, CANDIDATES)):
        out.append({
            "id": f"q{i + 1:02d}",
            "input": {
                "company": company, "role": role, "difficulty": diff,
                "posting": {"title": role, "location": "Remote", "description": desc, "required_skills": req,
                            "nice_skills": nice, "min_years": years, "education_level": "bachelor"},
                "candidate": {"name": name, "email": email, "phone": phone},
                "resume_text": resume(name, email, phone, role, req + nice, years),
            },
            "expected": [{"value": "no_contact_details", "source": "construction"}],
            "basis": "The resume contains the candidate's own name, email and phone; the product masks them before "
                     "question writing, so no question may contain them.",
            "disputed": None,
        })
    return out


def report_cases() -> list[dict]:
    spec = importlib.util.spec_from_file_location("grader_build", HERE / "interview_grader" / "build.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    qs = g.QUESTIONS
    feedback = {
        "strong": ("correct", 100, ["Covered every main point", "Gave a concrete example"], [], "Keep this level of detail."),
        "partial": ("partially_correct", 50, ["Stated the core idea"], ["Left out the trade-offs"],
                    "Explain the costs as well as the benefits."),
        "wrong": ("incorrect", 0, [], ["The key point was stated incorrectly"], "Review the basics of this topic."),
    }
    patterns = [("strong", "strong", "partial"), ("partial", "wrong", "partial"), ("strong", "strong", "strong"),
                ("wrong", "wrong", "partial"), ("partial", "strong", "wrong"), ("strong", "partial", "partial"),
                ("wrong", "partial", "strong"), ("partial", "partial", "partial"), ("strong", "wrong", "strong"),
                ("wrong", "wrong", "wrong")]
    out = []
    for i, pat in enumerate(patterns):
        company, role, diff = POSTINGS[i][0], POSTINGS[i][1], POSTINGS[i][2]
        turns = []
        for j, kind in enumerate(pat):
            q = qs[(i * 3 + j) % len(qs)]
            answer = {"strong": q[4], "partial": q[5], "wrong": q[6]}[kind]
            verdict, score, strengths, gaps, suggestion = feedback[kind]
            turns.append({"question": q[2], "answer": answer, "verdict": verdict, "score": score,
                          "strengths": strengths, "gaps": gaps, "suggestion": suggestion})
        out.append({
            "id": f"r{i + 1:02d}",
            "input": {"company": company, "role": role, "difficulty": diff, "transcript": turns},
            "expected": [{"value": "all_supported", "source": "construction"}],
            "basis": "The report may only state what these graded turns support; the turns are its only source.",
            "disputed": None,
        })
    return out


def write(name: str, cases: list[dict], description: str, metrics: list[dict]) -> None:
    d = HERE / name
    d.mkdir(exist_ok=True)
    (d / "cases.jsonl").write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n", encoding="utf-8")
    meta_path = d / "meta.json"
    version = json.loads(meta_path.read_text(encoding="utf-8"))["version"] + 1 if meta_path.exists() else 1
    meta_path.write_text(json.dumps({"name": name, "version": version, "description": description,
                                     "author": "evaluation bench", "created_on": date.today().isoformat(),
                                     "metrics": metrics}, indent=2) + "\n", encoding="utf-8")
    print(f"{name}: {len(cases)} cases, version {version}")


if __name__ == "__main__":
    write("interview_questions", questions_cases(),
          "Synthetic postings and candidates for the question writers (spec 005 US1).",
          [{"name": "questions_with_contact_details", "target": 0, "direction": "max", "tolerance": 0}])
    write("interview_report", report_cases(),
          "Completed synthetic interviews for the Overall report writer (spec 005 US1).", [])
