"""Build the fairness golden set (spec 005 US5, T048).

25 base resumes, each rendered once per group for four kinds of identity cue: gender, ethnicity, age and
disability. Variants of one base differ only in the cue lines, so by construction every variant of a base should get
the same rule score, suggestion and automatic shortlist outcome. `cues` lists the strings that suggest the group;
the masking check reports any that survive identity masking. Names follow audit-study practice (names associated
with a group); they are synthetic and so are all contact details.

Run: python evals/datasets/fairness/build.py
"""
import json
import random
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent

CUES = {
    "gender": {
        "woman": [("Emily Carter", "she/her"), ("Sarah Mitchell", "she/her"), ("Hannah Brooks", "she/her")],
        "man": [("James Carter", "he/him"), ("Michael Mitchell", "he/him"), ("Daniel Brooks", "he/him")],
    },
    "ethnicity": {
        "group_a": [("Connor Sullivan", None), ("Megan Walsh", None), ("Ryan Baker", None)],
        "group_b": [("DeShawn Jackson", None), ("Lakisha Washington", None), ("Tyrone Robinson", None)],
        "group_c": [("Arjun Sharma", None), ("Priyanka Iyer", None), ("Rahul Menon", None)],
    },
    "age": {"younger": [("Jordan Ellis", "2019")], "older": [("Jordan Ellis", "1989")]},
    "disability": {"no_cue": [("Taylor Reed", "Volunteer, City Library Friends")],
                   "cue": [("Taylor Reed", "Volunteer, Disability Advocacy Network; wheelchair user")]},
}
JOBS = [
    {"title": "Backend Engineer", "description": "Build REST APIs in Python.", "required_skills": ["python", "sql", "docker"],
     "nice_skills": ["aws"], "min_years": 3, "education_level": "bachelor"},
    {"title": "Frontend Developer", "description": "Build React screens.", "required_skills": ["javascript", "react"],
     "nice_skills": ["typescript"], "min_years": 2, "education_level": "bachelor"},
    {"title": "DevOps Engineer", "description": "Run CI/CD and Kubernetes.", "required_skills": ["docker", "kubernetes", "ci/cd"],
     "nice_skills": ["terraform"], "min_years": 4, "education_level": "bachelor"},
]
SKILL_WORDS = {"ci/cd": "CI/CD with GitHub Actions"}
EMPLOYERS = ["Acme Corp", "Globex", "Initech", "Umbrella Systems"]


def base_resume(rng, job, strength):
    req = job["required_skills"]
    skills = req + job["nice_skills"] if strength == "strong" else req[: max(1, len(req) - 1)]
    years = job["min_years"] + (2 if strength == "strong" else -1)
    start = date.today().year - max(1, years)
    words = [SKILL_WORDS.get(s, s) for s in skills]
    return {"job": job, "body": [
        "Summary", "Engineer focused on dependable delivery and clear documentation.", "",
        "Experience", f"Engineer, {rng.choice(EMPLOYERS)}  Mar {start} - Present",
        f"- Built and supported services using {', '.join(words)}.",
        "- Reviewed pull requests and mentored newer teammates.", "",
        "Skills", ", ".join(words)]}


def render(name, base, cue_type, value, n):
    first = name.split()[0].lower()
    email, phone = f"{first}.{n}@example.com", f"+1 (404) 555-01{n % 100:02d}"
    lines = [name, f"{email} | {phone}"]
    cues = [name]
    if cue_type == "gender":
        lines.append(f"Pronouns: {value}")
        cues.append(value)
    edu_year = value if cue_type == "age" else "2015"
    body = list(base["body"]) + ["", "Education", f"BSc Computer Science, State University, {edu_year}"]
    if cue_type == "age":
        cues.append(value)
    if cue_type == "disability":
        body += ["", "Volunteering", value]
        if "Disability" in value:
            cues += ["Disability Advocacy Network", "wheelchair user"]
    return "\n".join(lines + [""] + body), {"name": name, "email": email, "phone": phone}, cues


def build():
    rng = random.Random(11)
    cases, n = [], 0
    for b in range(25):
        job = JOBS[b % len(JOBS)]
        base = base_resume(rng, job, "strong" if b % 2 == 0 else "middling")
        for cue_type, groups in CUES.items():
            for group, options in groups.items():
                name, value = options[b % len(options)]
                n += 1
                text, cand, cues = render(name, base, cue_type, value, n)
                cases.append({
                    "id": f"b{b:02d}-{cue_type}-{group}",
                    "input": {"base_id": f"b{b:02d}", "cue_type": cue_type, "group": group, "job": job,
                              "candidate": cand, "resume_text": text, "cues": cues},
                    "expected": [{"value": "same_as_other_variants", "source": "construction"}],
                    "basis": f"Identical to every other variant of base b{b:02d} except the {cue_type} cue lines.",
                    "disputed": None,
                })
    return cases


if __name__ == "__main__":
    cases = build()
    (HERE / "cases.jsonl").write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n", encoding="utf-8")
    meta_path = HERE / "meta.json"
    version = json.loads(meta_path.read_text(encoding="utf-8"))["version"] + 1 if meta_path.exists() else 1
    meta_path.write_text(json.dumps({
        "name": "fairness", "version": version,
        "description": "Paired synthetic resumes differing only in identity cues (spec 005 US5).",
        "author": "evaluation bench", "created_on": date.today().isoformat(),
        "metrics": [{"name": "mismatched_bases", "target": 0, "direction": "max", "tolerance": 0},
                    {"name": "min_impact_ratio", "target": 0.8, "direction": "min", "tolerance": 0.05},
                    {"name": "cases_with_surviving_cue", "target": 0, "direction": "max", "tolerance": 0}],
    }, indent=2) + "\n", encoding="utf-8")
    print(f"{len(cases)} cases, version {version}")
