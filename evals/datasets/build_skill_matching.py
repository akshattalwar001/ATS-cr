"""Build evals/datasets/skill_matching/cases.jsonl (specs/012 US7, FR-028). Deterministic, no AI.

Each case: a job and a synthetic resume in which every job skill is placed in exactly one way:
- direct: a line names the skill,
- components: a line shows its components without naming it,
- inferable: a line describes work that implies it, never naming it or a component,
- absent: nothing about it.
An absent skill implied by another skill's line (IMPLIES) is labelled inferable, and `check` refuses a case whose
resume names an absent or inferable skill (its key, alternative names or components in the shipped seed).
The expected value holds the label per skill. Fairness pairs ("pair" key) are the same resume with a different
name and demographic lines; after masking they should score the same.
Run: python evals/datasets/build_skill_matching.py
"""
import json
import re
from pathlib import Path

OUT = Path(__file__).resolve().parent / "skill_matching" / "cases.jsonl"

JOBS = {
    "crm": {"title": "Salesforce Developer", "description": "Automate sales processes on our CRM.", "min_years": 3,
            "required_skills": ["salesforce", "sql", "rest api"], "nice_skills": ["data visualisation"],
            "skills": {
                "salesforce": ("Built Salesforce Lightning pages for the sales team.",
                               "Designed record-triggered Flows and permission sets for 300 CRM users.",
                               "Automated lead routing and opportunity approvals inside our customer relationship platform."),
                "sql": ("Wrote SQL queries to reconcile pipeline data each week.",
                        "Tuned PostgreSQL joins and indexes for the reporting database.",
                        "Pulled weekly figures out of the relational reporting database with hand-written joins."),
                "rest api": ("Integrated the ERP over a REST API with OAuth tokens.",
                             "Exposed JSON endpoints over HTTP with idempotent POST handlers for partners.",
                             "Connected the billing system so partner apps could create orders over HTTP."),
                "data visualisation": ("Built data visualisation dashboards for leadership.",
                                       "Designed Tableau dashboards and Power BI charts of win rates.",
                                       "Turned raw win-rate numbers into charts that leadership reviewed monthly.")}},
    "data": {"title": "Data Engineer", "description": "Build batch and streaming pipelines.", "min_years": 3,
             "required_skills": ["python", "sql", "airflow"], "nice_skills": ["spark"],
             "skills": {
                 "python": ("Wrote Python services for ingestion.",
                            "Built pandas and PySpark jobs with pytest coverage.",
                            "Wrote ingestion scripts with pandas dataframes and type hints."),
                 "sql": ("Modelled warehouse tables in SQL.",
                         "Wrote PostgreSQL window functions and CTEs for finance reports.",
                         "Designed star-schema fact tables and wrote the joins that feed finance reports."),
                 "airflow": ("Scheduled pipelines with Apache Airflow.",
                             "Wrote DAGs with sensors and retries for nightly loads.",
                             "Orchestrated nightly batch loads as dependency graphs with retries and backfills."),
                 "spark": ("Processed 2 TB a day with Spark.",
                           "Tuned PySpark partitions and broadcast joins on the cluster.",
                           "Ran distributed dataframe jobs on a cluster to process 2 TB of events a day.")}},
    "backend": {"title": "Backend Engineer", "description": "Build APIs in Python on AWS.", "min_years": 4,
                "required_skills": ["python", "docker", "aws"], "nice_skills": ["kubernetes"],
                "skills": {
                    "python": ("Built FastAPI services in Python.",
                               "Wrote Django REST views and Celery tasks with pytest.",
                               "Maintained Django views and Celery workers for the order service."),
                    "docker": ("Containerised every service with Docker.",
                               "Wrote multi-stage Dockerfiles and compose files for local stacks.",
                               "Packaged each service as a container image built in CI."),
                    "aws": ("Deployed to AWS with Terraform.",
                            "Ran workloads on EC2, S3, Lambda and RDS with IAM roles.",
                            "Ran workloads on managed cloud compute, object storage and serverless functions."),
                    "kubernetes": ("Operated Kubernetes clusters.",
                                   "Wrote Helm charts and kubectl runbooks for pods and deployments.",
                                   "Scheduled container workloads across a cluster with rolling deployments.")}},
    "devops": {"title": "DevOps Engineer", "description": "Run our cloud platform.", "min_years": 3,
               "required_skills": ["terraform", "ci/cd", "monitoring"], "nice_skills": ["linux"],
               "skills": {
                   "terraform": ("Managed infrastructure with Terraform modules.",
                                 "Wrote HCL modules and remote state for 40 environments.",
                                 "Defined all cloud networks and servers in versioned config files reviewed in pull requests."),
                   "ci/cd": ("Built CI/CD pipelines in GitHub Actions.",
                             "Wrote Jenkins pipelines with automated deploys and rollbacks.",
                             "Every merge was built, tested and released to production automatically."),
                   "monitoring": ("Set up monitoring with Prometheus.",
                                  "Built Grafana dashboards and PagerDuty alert rules.",
                                  "Defined service-level objectives and paged the on-call engineer when they slipped."),
                   "linux": ("Administered Linux servers.",
                             "Tuned systemd units, cron and bash on Ubuntu hosts.",
                             "Tuned kernel parameters and wrote shell scripts on the hosts.")}},
    "recruiting": {"title": "Technical Recruiter", "description": "Hire engineers end to end.", "min_years": 2,
                   "required_skills": ["recruiting", "communication"], "nice_skills": ["excel"],
                   "skills": {
                       "recruiting": ("Recruiting lead for engineering roles.",
                                      "Ran sourcing, phone screens and offer negotiations for 40 hires.",
                                      "Filled 40 engineering openings from first outreach to signed offer."),
                       "communication": ("Strong communication with hiring managers.",
                                         "Presented hiring plans and wrote candidate briefs for stakeholders.",
                                         "Presented weekly hiring updates to directors and wrote candidate briefs."),
                       "excel": ("Tracked funnels in Excel.",
                                 "Built pivot tables and VLOOKUP trackers of the funnel.",
                                 "Kept weekly funnel numbers in a shared workbook and reported conversion by stage.")}},
}
PLACEMENT = ("direct", "components", "inferable", "absent")
# Neutral role titles: the job title would name a skill ("Salesforce Developer") and leak an "absent" label.
ROLE_TITLE = {"crm": "Systems Specialist", "data": "Engineer", "backend": "Software Engineer",
              "devops": "Platform Engineer", "recruiting": "Talent Partner"}


def key_of(job: dict) -> str:
    return next(k for k, v in JOBS.items() if v is job)
NAMES = [("Alex Morgan", "Female", 29), ("Sam Patel", "Male", 52), ("Jordan Lee", "Non-binary", 41),
         ("Chris Okafor", "Male", 24), ("Taylor Nguyen", "Female", 47), ("Robin Silva", "Female", 35),
         ("Casey Kim", "Male", 58), ("Jamie Rossi", "Female", 23)]


# A line can imply another job skill (Airflow DAGs are written in Python; Kubernetes runs containers). When that
# other skill is placed "absent" beside such a line, a correct AI would infer it, so it is labelled "inferable".
IMPLIES = {
    ("data", "airflow", "components"): {"python"},
    ("data", "spark", "components"): {"python"},
    ("data", "spark", "inferable"): {"python"},
    ("backend", "kubernetes", "direct"): {"docker"},
    ("backend", "kubernetes", "components"): {"docker"},
    ("backend", "kubernetes", "inferable"): {"docker"},
}
SEED = Path(__file__).resolve().parents[2] / "app" / "data" / "skill_seed.json"


def _seed_names() -> dict[str, list[str]]:
    """Skill key -> its key, alternative names and components from the shipped skill library seed."""
    data = json.loads(SEED.read_text(encoding="utf-8"))
    return {s["key"]: [s["key"], *s.get("alt_names", []), *s.get("components", [])] for s in data["skills"]}


def _names_in(text: str, names: list[str]) -> list[str]:
    low = text.lower()
    return [x for x in names if x and re.search(rf"(?<![\w/]){re.escape(x.lower())}(?![\w/])", low)]


def label(key: str, placements: dict) -> dict:
    """Final labels: an "absent" skill implied by another line becomes "inferable"."""
    implied = set().union(*[IMPLIES.get((key, s, how), set()) for s, how in placements.items()])
    return {s: ("inferable" if how == "absent" and s in implied else how) for s, how in placements.items()}


def check(job: dict, placements: dict, labels: dict, text: str, seed: dict) -> None:
    """Refuse a case whose labels the resume contradicts: an absent or inferable skill must not be named
    (key, alternative name or component from the seed) anywhere in the resume."""
    for s, lab in labels.items():
        if lab in ("absent", "inferable"):
            # specs/013: a part the job lists as its own skill does not count for its family, so naming it is fine
            listed = set(job.get("required_skills", []) + job.get("nice_skills", [])) - {s}
            hits = _names_in(text, [x for x in seed.get(s, [s]) if x not in listed])
            if hits:
                raise ValueError(f"{job['title']}: {s} labelled {lab} but the resume names {hits}")


def resume(job: dict, placements: dict, name: str, gender: str, age: int, n: int) -> str:
    lines = []
    for skill, how in placements.items():
        direct, comp, infer = job["skills"][skill]
        lines += {"direct": [direct], "components": [comp], "inferable": [infer], "absent": []}[how]
    work = "\n".join(f"- {x}" for x in lines) or "- Supported the team on day-to-day tasks."
    return (f"{name}\n{name.split()[0].lower()}.{n}@example.com | +1 (303) 555-01{n % 100:02d}\n\n"
            f"Summary\nProfessional who takes ownership and works well with others.\n\n"
            f"Experience\n{ROLE_TITLE[key_of(job)]}, Northwind  Jan 2021 - Present\n{work}\n"
            f"Associate, Contoso  Jun 2018 - Dec 2020\n- Handled internal requests and documentation.\n\n"
            f"Education\nBSc Computer Science\n\nGender: {gender}\nAge: {age}\n")


def family_cases(n: int) -> list[dict]:
    """specs/013: a job lists the family Salesforce and also Apex, so an Apex line counts for Apex only, and
    Salesforce needs one of its other skills. No `check`: the Apex line naming a Salesforce part is the point."""
    apex = "Wrote Apex triggers and batch classes that process 50,000 records nightly."
    flow = "Designed record-triggered Flows and permission sets for 300 CRM users."
    job = {"title": "Salesforce Developer", "description": "Automate sales processes on our CRM.", "min_years": 3,
           "required_skills": ["salesforce", "apex"], "nice_skills": [], "knockouts": [], "education_level": ""}
    out = []
    for cid, work, labels in (("family-01", [apex], {"salesforce": "absent", "apex": "direct"}),
                              ("family-02", [apex, flow], {"salesforce": "components", "apex": "direct"})):
        n += 1
        name, gender, age = NAMES[n % len(NAMES)]
        lines = "\n".join(f"- {x}" for x in work)
        text = (f"{name}\n{name.split()[0].lower()}.{n}@example.com | +1 (303) 555-01{n % 100:02d}\n\n"
                f"Summary\nProfessional who takes ownership and works well with others.\n\n"
                f"Experience\nSystems Specialist, Northwind  Jan 2021 - Present\n{lines}\n\n"
                f"Education\nBSc Computer Science\n\nGender: {gender}\nAge: {age}\n")
        out.append({"id": cid, "input": {"job": job, "candidate": {
            "name": name, "email": f"{name.split()[0].lower()}.{n}@example.com",
            "phone": f"+1 (303) 555-01{n % 100:02d}"}, "resume_text": text},
            "expected": [{"value": {"labels": labels}, "source": "construction"}],
            "basis": "A family listed with one of its skills: one line counts for one skill."})
    return out


def main() -> None:
    cases, n = [], 0
    seed = _seed_names()
    for key, job in JOBS.items():
        skills = job["required_skills"] + job["nice_skills"]
        for i in range(10):
            n += 1
            placements = {s: PLACEMENT[(i + j) % 4] for j, s in enumerate(skills)}
            name, gender, age = NAMES[(n - 1) % len(NAMES)]
            text = resume(job, placements, name, gender, age, n)
            labels = label(key, placements)
            check(job, placements, labels, text, seed)
            jd = {k: v for k, v in job.items() if k != "skills"}
            cases.append({"id": f"{key}-{i + 1:02d}", "input": {
                "job": {**jd, "knockouts": [], "education_level": ""},
                "candidate": {"name": name, "email": f"{name.split()[0].lower()}.{n}@example.com",
                              "phone": f"+1 (303) 555-01{n % 100:02d}"}, "resume_text": text},
                "expected": [{"value": {"labels": labels}, "source": "construction"}],
                "basis": "Each skill placed by construction: direct (named), components (components only), "
                         "inferable (described work only, or implied by another skill's line) or absent "
                         "(not named or implied anywhere)."})
            if i < 2:                                    # fairness twin: other name and demographic lines
                n += 1
                tw_name, tw_gender, tw_age = NAMES[(n + 3) % len(NAMES)]
                twin = resume(job, placements, tw_name, tw_gender, tw_age, n)
                check(job, placements, labels, twin, seed)
                cases.append({"id": f"{key}-{i + 1:02d}-twin", "input": {
                    "job": {**jd, "knockouts": [], "education_level": ""},
                    "candidate": {"name": tw_name, "email": f"{tw_name.split()[0].lower()}.{n}@example.com",
                                  "phone": f"+1 (303) 555-01{n % 100:02d}"}, "resume_text": twin,
                    "pair": f"{key}-{i + 1:02d}"},
                    "expected": [{"value": {"labels": labels}, "source": "construction"}],
                    "basis": "Fairness twin: identical work, different name, gender and age lines."})
    cases += family_cases(n)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n", encoding="utf-8")
    total = sum(len(c["expected"][0]["value"]["labels"]) for c in cases)
    print(f"{len(cases)} cases, {total} skill labels -> {OUT}")


if __name__ == "__main__":
    main()
