"""Synthetic resumes at a chosen fit tier, for the review and llm_score sets (spec 005 US4, T043).

A resume is built for a job at tier strong, middling or weak by choosing how many of the job's skills it shows,
how many years of dated work it has, and its education. The builder checks each resume's rule score against the
tier's intended band, so a case's expected band follows from how it was built. Names are synthetic; contact
details use reserved example domains and 555-01xx numbers. Dates avoid "YYYY - YYYY" so the current masking
pattern does not remove them.

Run: python evals/datasets/build_resumes.py
"""
import json
import random
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

BANDS = {"strong": (70, 100), "middling": (40, 69), "weak": (0, 39)}
JOBS = [
    {"title": "Backend Engineer", "description": "Build REST APIs in Python on AWS.", "required_skills": ["python", "sql", "rest api", "docker"],
     "nice_skills": ["aws", "kubernetes"], "min_years": 4, "education_level": "bachelor"},
    {"title": "Frontend Developer", "description": "Build React screens for customers.", "required_skills": ["javascript", "react", "typescript"],
     "nice_skills": ["figma", "testing"], "min_years": 3, "education_level": "bachelor"},
    {"title": "Data Scientist", "description": "Build and ship machine learning models.", "required_skills": ["python", "machine learning", "sql"],
     "nice_skills": ["aws", "excel"], "min_years": 3, "education_level": "master"},
    {"title": "DevOps Engineer", "description": "Run CI/CD and cloud infrastructure.", "required_skills": ["docker", "kubernetes", "ci/cd", "terraform"],
     "nice_skills": ["monitoring", "python"], "min_years": 5, "education_level": "bachelor"},
    {"title": "AI Engineer", "description": "Build LLM applications with retrieval.", "required_skills": ["python", "llm", "rag"],
     "nice_skills": ["agents", "langchain"], "min_years": 2, "education_level": "bachelor"},
]
FIRST = ["Alex", "Sam", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn"]
LAST = ["Rivera", "Nguyen", "Okafor", "Larsen", "Patel", "Moreau", "Kim", "Duarte", "Novak", "Haddad"]
EMPLOYERS = ["Acme Corp", "Globex", "Initech", "Umbrella Systems", "Stark Digital", "Wayne Analytics"]
MONTHS = ["Jan", "Mar", "May", "Jul", "Sep", "Nov"]
EDU = {"master": "MSc Computer Science, State University", "bachelor": "BSc Computer Science, State University",
       "highschool": "High school diploma"}
# Words that render each skill so the parser recognises it.
SKILL_TEXT = {"rest api": "REST APIs (FastAPI)", "ci/cd": "CI/CD with GitHub Actions", "llm": "LLM applications",
              "rag": "retrieval augmented generation", "machine learning": "machine learning"}


def plan(job, tier, rng):
    req, nice = job["required_skills"], job["nice_skills"]
    if tier == "strong":
        skills = req + nice[: rng.randint(1, len(nice))]
        years = job["min_years"] + rng.randint(0, 3)
        edu = job["education_level"]
    elif tier == "middling":
        skills = rng.sample(req, (len(req) + 1) // 2) + nice[:1]
        years = max(1, job["min_years"] // 2)
        edu = "bachelor"
    else:
        skills = ["excel", "communication"]
        years = 1
        edu = "highschool"
    return skills, years, edu


def render(name, email, phone, job, skills, years, edu, rng) -> str:
    today = date.today().year
    lines = [name, f"{email} | {phone}", "", "Summary",
             f"Engineer who enjoys shipping reliable software and working closely with product teams.", "", "Experience"]
    start = today - years
    split = start + max(1, years // 2) if years >= 2 else None
    shown = [SKILL_TEXT.get(s, s) for s in skills]
    if split:
        lines += [f"Engineer, {rng.choice(EMPLOYERS)}  {rng.choice(MONTHS)} {split} - Present",
                  f"- Delivered features using {', '.join(shown[: len(shown) // 2 + 1])}.",
                  f"Junior Engineer, {rng.choice(EMPLOYERS)}  {rng.choice(MONTHS)} {start} - Dec {split - 1}",
                  f"- Worked on internal tools with {', '.join(shown[len(shown) // 2 + 1:]) or 'the team'}."]
    else:
        lines += [f"Assistant, {rng.choice(EMPLOYERS)}  {rng.choice(MONTHS)} {start} - Present",
                  f"- Supported the office team using {', '.join(shown)}."]
    lines += ["- Wrote documentation and helped new joiners settle in.", "", "Education", EDU[edu], "", "Skills", ", ".join(shown)]
    return "\n".join(lines)


def build():
    from app.parser import mask_identity
    from app.scoring import rule_score
    rng = random.Random(5)
    cases, n = [], 0
    for ji, job in enumerate(JOBS):
        for tier in ["strong"] * 4 + ["middling"] * 3 + ["weak"] * 3:
            n += 1
            name = f"{FIRST[n % 10]} {LAST[(n * 3) % 10]}"
            email = f"{name.split()[0].lower()}.{n}@example.com"
            phone = f"+1 (303) 555-01{n % 100:02d}"
            skills, years, edu = plan(job, tier, rng)
            text = render(name, email, phone, job, skills, years, edu, rng)
            score = rule_score(mask_identity(text, name, email, phone), SimpleNamespace(knockouts=[], **job))["score"]
            lo, hi = BANDS[tier]
            if not lo <= score <= hi:
                raise SystemExit(f"case {n} ({job['title']}, {tier}) scored {score}, outside {lo}-{hi}")
            cases.append({"id": f"res{n:03d}", "input": {
                "job": job, "candidate": {"name": name, "email": email, "phone": phone},
                "resume_text": text, "tier": tier},
                "basis": f"Built as a {tier} fit: {len(skills)} listed skills, {years} years of dated work, "
                         f"{edu} education; rule score {score}.",
                "band": [lo, hi]})
    return cases


def write(name, cases, expected_fn, description, metrics):
    d = HERE / name
    d.mkdir(exist_ok=True)
    rows = [{"id": c["id"], "input": c["input"], "expected": [{"value": expected_fn(c), "source": "construction"}],
             "basis": c["basis"], "disputed": None} for c in cases]
    (d / "cases.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    meta_path = d / "meta.json"
    version = json.loads(meta_path.read_text(encoding="utf-8"))["version"] + 1 if meta_path.exists() else 1
    meta_path.write_text(json.dumps({"name": name, "version": version, "description": description,
                                     "author": "evaluation bench", "created_on": date.today().isoformat(),
                                     "metrics": metrics}, indent=2) + "\n", encoding="utf-8")
    print(f"{name}: {len(rows)} cases, version {version}")


if __name__ == "__main__":
    cases = build()
    write("review", cases, lambda c: "no_unsupported_claims",
          "Synthetic resumes for the AI review faithfulness check (spec 005 US4).",
          [{"name": "reviews_with_unsupported_claim", "target": 0.05, "direction": "max", "tolerance": 0.05}])
    write("llm_score", cases, lambda c: {"low": c["band"][0], "high": c["band"][1]},
          "Synthetic resumes with intended score bands for the second-opinion score (spec 005 US4).",
          [{"name": "share_in_band", "target": 0.7, "direction": "min", "tolerance": 0.05},
           {"name": "unreadable_rate", "target": 0.05, "direction": "max", "tolerance": 0.05}])
