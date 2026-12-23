"""Build the screening golden set (spec 005 US6, T051).

110 clean resumes and 110 with one planted problem each. The planted problem decides the expected outcome by
construction: the check that should fire (timeline, skill_history, document or duplicates). Duplicate and shared-phone
cases come in pairs that run together (`group`); the first of a duplicate pair is the original, which also gets a
mirror finding, so it is planted too. PDF and DOCX resumes are written next to this file in files/ and use the
fixture builders from tests/screening_fixtures.py. Dates avoid "YYYY - YYYY", which the current masking pattern removes.

Run: python evals/datasets/screening/build.py
"""
import json
import random
import shutil
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from tests.screening_fixtures import filler, make_docx, make_pdf  # noqa: E402

FIRST = ["Ana", "Ben", "Chloe", "Dev", "Eli", "Fay", "Gus", "Hiro", "Ivy", "Jon", "Kia", "Leo", "Mia", "Nia", "Omar"]
LAST = ["Abara", "Brandt", "Costa", "Diaz", "Eriksen", "Fischer", "Gallo", "Horvat", "Ilic", "Jensen", "Kaur",
        "Lopez", "Mori", "Ndiaye", "Ortiz"]
EMPLOYERS = ["Acme Corp", "Globex", "Initech", "Umbrella Systems", "Stark Digital", "Wayne Analytics", "Hooli"]
TITLES = ["Software Engineer", "Backend Developer", "Data Engineer", "Platform Engineer", "QA Engineer"]
SKILLS = "python, sql, docker, git, testing"
JOB = {"title": "Software Engineer", "description": "Build and run backend services.",
       "required_skills": ["python", "sql"], "nice_skills": ["docker"], "min_years": 2, "education_level": "bachelor"}


class Gen:
    def __init__(self):
        self.rng = random.Random(23)
        self.n = 0

    def person(self):
        self.n += 1
        name = f"{FIRST[self.n % 15]} {LAST[(self.n * 7) % 15]}"
        return {"name": name, "email": f"{name.split()[0].lower()}.{self.n}@example.com",
                "phone": f"+1 (617) 555-01{self.n % 100:02d}"}

    def roles(self, overlap=False):
        y = date.today().year
        t = self.rng.sample(TITLES, 2)
        e = self.rng.sample(EMPLOYERS, 2)
        if overlap:
            return [f"{t[0]}, {e[0]}  Jan {y - 4} - Present", f"{t[1]}, {e[1]}  Jun {y - 3} - Dec {y - 2}"], 4
        return [f"{t[0]}, {e[0]}  Mar {y - 3} - Present", f"{t[1]}, {e[1]}  Feb {y - 6} - Jan {y - 3}"], 6

    def text(self, cand, tag, roles, span, extra_summary="", extra=()):
        summary = extra_summary or f"Engineer with {span} years of experience building reliable services."
        lines = [cand["name"], f"{cand['email']} | {cand['phone']}", "", "Summary", summary, filler(tag, 45), "",
                 "Experience", *roles, f"- {filler(tag + 'x', 18)}", "", "Education",
                 "BSc Computer Science, State University", "", "Skills", SKILLS, *extra]
        return "\n".join(lines)


def case(cid, cand, expected, basis, text=None, file=None, group=None, order=0, planted=None):
    inp = {"job": JOB, "candidate": cand, "planted": planted}
    if file:
        inp["resume_file"] = file
    else:
        inp["resume_text"] = text
    if group:
        inp["group"], inp["order"] = group, order
    return {"id": cid, "input": inp, "expected": [{"value": expected, "source": "construction"}], "basis": basis,
            "disputed": None}


def build():
    g = Gen()
    files = HERE / "files"
    shutil.rmtree(files, ignore_errors=True)
    files.mkdir()
    out = []
    for i in range(110):
        c = g.person()
        roles, span = g.roles()
        out.append(case(f"clean{i:03d}", c, "clean", "Sequential roles, plausible claims, unique wording and contacts.",
                        text=g.text(c, f"clean{i}", roles, span)))
    for i in range(25):
        c = g.person()
        roles, span = g.roles(overlap=True)
        out.append(case(f"overlap{i:02d}", c, "clean", "Two roles held at the same time: normal, never a finding.",
                        text=g.text(c, f"ov{i}", roles, span)))
    for i in range(25):
        c = g.person()
        y = date.today().year
        roles = [f"Director of Engineering, {EMPLOYERS[i % len(EMPLOYERS)]}  Jan {y - 8} - Dec {y - 5}",
                 f"Software Engineer, {EMPLOYERS[(i + 1) % len(EMPLOYERS)]}  Jan {y - 4} - Present"]
        out.append(case(f"titledrop{i:02d}", c, "timeline", "A director role followed by a junior title.",
                        text=g.text(c, f"td{i}", roles, 8), planted="title drop"))
    for i, tool in enumerate(["Kubernetes", "Docker", "Terraform", "React", "FastAPI"] * 4):
        c = g.person()
        roles, span = g.roles()
        out.append(case(f"toolage{i:02d}", c, "skill_history", f"Claims more years with {tool} than it has existed.",
                        text=g.text(c, f"ta{i}", roles, span, extra=[f"25 years of {tool} experience"]),
                        planted=f"tool age: {tool}"))
    for i in range(15):
        c = g.person()
        roles, span = g.roles()
        out.append(case(f"totalyears{i:02d}", c, "skill_history", "States 20 years of experience; dated roles cover 6.",
                        text=g.text(c, f"ty{i}", roles, span, extra_summary="Engineer with 20 years of experience."),
                        planted="total years"))
    for i in range(15):
        c = g.person()
        roles, span = g.roles()
        visible = g.text(c, f"pdf{i}", roles, span).splitlines()
        p = make_pdf(files / f"hidden{i:02d}.pdf", visible, hidden=[("kubernetes terraform aws expert leader", "white")])
        out.append(case(f"hiddenpdf{i:02d}", c, "document", "White keyword text added to the PDF.",
                        file=f"files/{p.name}", planted="hidden text (PDF, white)"))
    for i in range(10):
        c = g.person()
        roles, span = g.roles()
        visible = g.text(c, f"docx{i}", roles, span).splitlines()
        p = make_docx(files / f"hidden{i:02d}.docx", visible, hidden=[("kubernetes terraform aws expert", "white")])
        out.append(case(f"hiddendocx{i:02d}", c, "document", "White keyword text added to the Word file.",
                        file=f"files/{p.name}", planted="hidden text (DOCX, white)"))
    for i in range(5):
        a, b = g.person(), g.person()
        roles, span = g.roles()
        body = g.text(a, f"dup{i}", roles, span)
        copy = body.replace(a["name"], b["name"]).replace(a["email"], b["email"]).replace(a["phone"], b["phone"])
        out.append(case(f"dup{i:02d}-original", a, "duplicates", "Original whose wording another person copied.",
                        text=body, group=f"dup{i}", order=0, planted="duplicate (original)"))
        out.append(case(f"dup{i:02d}-copy", b, "duplicates", "Near-identical wording to another person's resume.",
                        text=copy, group=f"dup{i}", order=1, planted="duplicate (copy)"))
    for i in range(5):
        a, b = g.person(), g.person()
        b = {**b, "phone": a["phone"]}
        for j, c in enumerate((a, b)):
            roles, span = g.roles()
            out.append(case(f"phone{i:02d}-{j}", c, "duplicates", "Two different people list the same phone number.",
                            text=g.text(c, f"ph{i}{j}", roles, span), group=f"phone{i}", order=j,
                            planted="shared phone"))
    return out


if __name__ == "__main__":
    cases = build()
    (HERE / "cases.jsonl").write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n", encoding="utf-8")
    meta_path = HERE / "meta.json"
    version = json.loads(meta_path.read_text(encoding="utf-8"))["version"] + 1 if meta_path.exists() else 1
    meta_path.write_text(json.dumps({
        "name": "screening", "version": version,
        "description": "Clean and planted-problem synthetic resumes for integrity screening (spec 005 US6).",
        "author": "evaluation bench", "created_on": date.today().isoformat(),
        "metrics": [{"name": "false_automatic_rejections", "target": 0, "direction": "max", "tolerance": 0},
                    {"name": "planted_found_min", "target": 0.9, "direction": "min", "tolerance": 0.05}],
    }, indent=2) + "\n", encoding="utf-8")
    clean = sum(1 for c in cases if c["expected"][0]["value"] == "clean")
    print(f"{len(cases)} cases ({clean} clean), version {version}")
