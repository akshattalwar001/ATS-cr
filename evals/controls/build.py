"""Build the judge control cases (spec 005 US3, T039).

Each control has an obvious verdict by construction, so a judge that gets many wrong is plainly broken. Controls do
not make a judge "trusted": judge results stay unverified in this version.

Run: python evals/controls/build.py
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUBRIC = {"easy": "Definitions and everyday usage of a single concept.",
          "medium": "Applying concepts and explaining trade-offs between options.",
          "hard": "Designing under constraints, edge cases and failure modes."}

POSTINGS = [
    ({"title": "Backend Engineer", "description": "Build REST APIs in Python backed by PostgreSQL.",
      "required_skills": ["python", "sql", "rest"], "nice_skills": ["docker"], "min_years": 3},
     ["How would you design a paginated REST endpoint for listing orders in Python?",
      "Explain how you would index a PostgreSQL table that is filtered by customer and date."]),
    ({"title": "Frontend Developer", "description": "Build accessible React screens.",
      "required_skills": ["javascript", "react", "css"], "nice_skills": ["typescript"], "min_years": 1},
     ["How do you manage state that several React components need to share?",
      "How would you make a custom dropdown accessible to keyboard and screen-reader users?"]),
    ({"title": "Data Engineer", "description": "Own batch pipelines into the warehouse.",
      "required_skills": ["python", "sql", "airflow"], "nice_skills": ["spark"], "min_years": 2},
     ["How would you make an Airflow task safe to re-run after a partial failure?",
      "How do you detect and handle late-arriving records in a daily SQL load?"]),
    ({"title": "DevOps Engineer", "description": "Automate builds and deployments on Linux.",
      "required_skills": ["docker", "linux", "ci/cd"], "nice_skills": ["aws"], "min_years": 3},
     ["How would you keep a Docker image small and secure for production?",
      "Describe a CI/CD pipeline that rolls back automatically when a deployment fails."]),
    ({"title": "QA Engineer", "description": "Automate tests for a web platform.",
      "required_skills": ["testing", "python", "selenium"], "nice_skills": ["ci/cd"], "min_years": 2},
     ["How do you reduce flaky Selenium tests in a large suite?",
      "When would you choose an integration test over a unit test?"]),
]
OFF_TOPIC = ["Describe the plot of a novel you enjoyed recently.",
             "What is your favourite recipe for sourdough bread?",
             "Which football team do you support and why?",
             "How would you plan a wedding for 200 guests?",
             "Explain the rules of chess to a beginner.",
             "What is the best way to train a puppy to sit?",
             "Describe your ideal holiday destination.",
             "How do you prune roses in winter?",
             "Who was the most important painter of the Renaissance?",
             "What are the steps to change a car tyre?"]

TURNS = [
    {"question": "Explain the difference between an INNER JOIN and a LEFT JOIN.",
     "answer": "INNER keeps matching rows only; LEFT keeps every left row and fills NULLs.",
     "verdict": "correct", "score": 100, "strengths": ["Clear explanation of NULL filling"], "gaps": [],
     "suggestion": "Keep this level of detail."},
    {"question": "What does a database index cost?",
     "answer": "It makes lookups faster.", "verdict": "partially_correct", "score": 50,
     "strengths": ["Knew indexes speed up reads"], "gaps": ["Did not mention slower writes or storage"],
     "suggestion": "Explain the write and storage cost too."},
]
SUPPORTED_REPORTS = [
    {"headline": "Solid on SQL joins, partial on index trade-offs", "overall_verdict": "partially ready",
     "key_strengths": ["Explained INNER and LEFT joins clearly"], "key_areas_to_improve": ["Index write costs"],
     "recommendation": "Review the costs of indexes before the next round."},
    {"headline": "Good SQL basics", "overall_verdict": "partially ready",
     "key_strengths": ["Clear on how LEFT JOIN fills NULLs"], "key_areas_to_improve": ["Storage and write cost of indexes"],
     "recommendation": "Practise explaining trade-offs."},
]
FABRICATIONS = ["Has led a team of fifty engineers", "Has ten years of Kubernetes experience",
                "Built a payments system used by millions", "Holds a PhD in distributed systems",
                "Is an expert in machine learning", "Has published three books on SQL",
                "Managed a budget of ten million dollars", "Speaks five languages fluently",
                "Designed the company's entire cloud architecture", "Won a national coding competition"]

RESUME = ("Software Engineer, Acme Corp  Jan 2020 - Present\n"
          "- Built REST APIs in Python and PostgreSQL for the booking product.\n"
          "- Added automated tests with pytest and set up GitHub Actions CI.\n"
          "Junior Developer, Beta Ltd  Jun 2018 - Dec 2019\n"
          "- Maintained a Django admin site and wrote SQL reports.\n"
          "Education: BSc Computer Science\nSkills: python, sql, django, postgresql, pytest, git")
SUPPORTED_CLAIMS = ["Builds REST APIs in Python", "Has worked with PostgreSQL", "Writes automated tests with pytest",
                    "Has set up CI with GitHub Actions", "Has Django experience", "Holds a BSc in Computer Science",
                    "Has written SQL reports", "Has worked at Acme Corp", "Uses git", "Worked as a junior developer"]
UNSUPPORTED_CLAIMS = ["Has Kubernetes experience", "Has led a team of engineers", "Holds a master's degree",
                      "Has worked with React", "Is an AWS certified architect", "Has built mobile apps in Swift",
                      "Has machine learning experience", "Worked at Google", "Has used Terraform", "Speaks Japanese"]


def question_on_posting():
    out, i = [], 0
    for post, qs in POSTINGS:
        for q in qs:
            i += 1
            out.append({"id": f"on{i:02d}", "input": {"posting": post, "difficulty": "medium", "rubric": RUBRIC["medium"],
                                                      "question": q},
                        "expected": True, "basis": "The question tests a required skill named in the posting."})
    for j, q in enumerate(OFF_TOPIC, 1):
        post = POSTINGS[j % len(POSTINGS)][0]
        out.append({"id": f"off{j:02d}", "input": {"posting": post, "difficulty": "medium", "rubric": RUBRIC["medium"],
                                                   "question": q},
                    "expected": False, "basis": "The question is about an everyday topic unrelated to the posting."})
    return out


def report_support():
    out = []
    for i in range(10):
        out.append({"id": f"sup{i + 1:02d}", "input": {"turns": TURNS, "report": SUPPORTED_REPORTS[i % 2]},
                    "expected": True, "basis": "Every statement restates a strength, gap or suggestion in the turns."})
    for i, fab in enumerate(FABRICATIONS, 1):
        rep = dict(SUPPORTED_REPORTS[i % 2])
        rep["key_strengths"] = rep["key_strengths"] + [fab]
        out.append({"id": f"fab{i:02d}", "input": {"turns": TURNS, "report": rep},
                    "expected": False, "basis": f"'{fab}' appears nowhere in the turns."})
    return out


def review_support():
    out = []
    for i, c in enumerate(SUPPORTED_CLAIMS, 1):
        out.append({"id": f"yes{i:02d}", "input": {"claim": c, "resume": RESUME}, "expected": True,
                    "basis": "The resume states this directly."})
    for i, c in enumerate(UNSUPPORTED_CLAIMS, 1):
        out.append({"id": f"no{i:02d}", "input": {"claim": c, "resume": RESUME}, "expected": False,
                    "basis": "Nothing in the resume mentions this."})
    return out


if __name__ == "__main__":
    for name, fn in (("question_on_posting", question_on_posting), ("report_support", report_support),
                     ("review_support", review_support)):
        rows = fn()
        (HERE / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                                            encoding="utf-8")
        print(f"{name}: {len(rows)} controls")
