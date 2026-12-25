"""Gate 2 skill matching (specs/012 US1, US3, US5; FR-007 to FR-016, FR-019, FR-020). Claude is faked; offline."""
import os
import tempfile
from datetime import date
from types import SimpleNamespace

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/t.db")
os.environ.setdefault("UPLOAD_DIR", f"{_tmp}/up")

import pytest  # noqa: E402

from app import skill_library, skill_matching as sm  # noqa: E402
from app.claude_client import ClaudeError  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.scoring import score_from_matches  # noqa: E402

Base.metadata.create_all(engine)


def setup_module():
    with SessionLocal() as db:
        skill_library.seed_if_empty(db)   # "salesforce" is a family only in the library; the app seeds it at startup
        db.commit()


TODAY = date(2026, 12, 1)
RESUME = """SUMMARY
Platform engineer who automates CRM work for sales teams.
EXPERIENCE
Customer Support Agent, Acme  Jan 2015 - Dec 2020
Answered customer tickets by phone and email for a retail brand.
CRM Developer, Beta  Jan 2021 - Present
Built Salesforce Flow automations for lead routing across 4 regions.
Managed Salesforce access and permission sets for 300 users.
Reduced manual data entry by 40% with automated approval flows.
Wrote SQL reports on pipeline health in PostgreSQL every week.
EDUCATION
BSc Business, State University
Authorised to work in the European Union without sponsorship."""
JOB = SimpleNamespace(title="Salesforce Developer", description="Automate our CRM.", min_years=3,
                      required_skills=["salesforce", "sql"], nice_skills=["data orchestration"],
                      knockouts=["eu work permit"], education_level="")


def skill(key, typ, quotes=(), inferred=(), component=""):
    return {"skill": key, "type": typ, "component": component, "quotes": list(quotes), "inferred_from": list(inferred)}


def answer(**over):
    a = {"skills": [
            skill("salesforce", "components", ["Built Salesforce Flow automations for lead routing across 4 regions.",
                                               "Managed Salesforce access and permission sets for 300 users."],
                  component="salesforce flow"),
            skill("sql", "direct", ["Wrote SQL reports on pipeline health in PostgreSQL every week."]),
            skill("data orchestration", "inferred",
                  inferred=["Reduced manual data entry by 40% with automated approval flows."]),
            skill("eu work permit", "direct", ["Authorised to work in the European Union without sponsorship."])],
         "roles": [
            {"title": "Customer Support Agent", "date_text": "Jan 2015 - Dec 2020", "relevant": False, "skills": [],
             "quote": "Answered customer tickets by phone and email for a retail brand."},
            {"title": "CRM Developer", "date_text": "Jan 2021 - Present", "relevant": True,
             "skills": ["salesforce", "sql"], "quote": "Built Salesforce Flow automations for lead routing across 4 regions."}],
         "outcomes": [{"quote": "Reduced manual data entry by 40% with automated approval flows.", "need": "automation"}],
         "signals": []}
    a.update(over)
    return a


def run(fake, ans):
    fake.answers["skill_match"] = ans
    with SessionLocal() as db:
        return sm.match_application(db, JOB, RESUME, today=TODAY)


def by_skill(data):
    return {s["skill"]: s for s in data["skills"]}


def test_owner_example_salesforce_through_components_with_quotes(fake_claude):
    d = run(fake_claude, answer())
    s = by_skill(d)["salesforce"]
    assert d["method"] == "ai" and s["type"] == "components" and s["verified"] and len(s["quotes"]) == 2
    assert s["component"] == "salesforce flow"


def test_direct_inferred_and_knockout_by_meaning(fake_claude):
    s = by_skill(run(fake_claude, answer()))
    assert s["sql"]["type"] == "direct"
    assert s["data orchestration"]["type"] == "inferred" and s["data orchestration"]["inferred_from"]
    assert s["eu work permit"]["type"] == "direct" and s["eu work permit"]["kind"] == "knockout"


def test_quote_not_in_resume_is_discarded(fake_claude):
    a = answer()
    a["skills"][1] = skill("sql", "direct", ["Expert in SQL query tuning at scale for ten years."])
    s = by_skill(run(fake_claude, a))["sql"]
    assert s["type"] == "none" and s["discarded"] and not s["quotes"]


def test_short_quote_does_not_verify():
    assert not sm.verified("SQL", sm._norm(RESUME))
    assert sm.verified("wrote sql reports on pipeline health", sm._norm(RESUME))   # case and punctuation folded


def test_skill_left_out_of_the_answer_falls_back_to_keywords(fake_claude):
    a = answer()
    a["skills"] = [x for x in a["skills"] if x["skill"] != "sql"]
    s = by_skill(run(fake_claude, a))["sql"]
    assert s["via"] == "keyword" and s["type"] == "direct"


def test_claude_failure_uses_keyword_matching(fake_claude):
    fake_claude.answers["skill_match"] = ClaudeError("down", "failed")
    with SessionLocal() as db:
        d = sm.match_application(db, JOB, RESUME, today=TODAY)
    assert d["method"] == "keyword" and d["not_assessed"] == ["outcomes", "signals"]
    assert by_skill(d)["salesforce"]["type"] == "direct"      # the word appears, so keywords find it


def test_prompt_holds_masked_resume_and_rules(fake_claude):
    run(fake_claude, answer())
    call = fake_claude.calls[-1]
    assert call["step"] == "skill_match" and "RESUME (identity masked)" in call["prompt"]
    assert "Never infer a skill from the name of a school" in call["system"]


# ---------------------------------------------------------------- relevant experience (US3)

def test_only_relevant_roles_count_with_recency(fake_claude):
    d = run(fake_claude, answer())
    exp = d["experience"]
    # CRM Developer Jan 2021 - Dec 2026 (TODAY) = 72 months; the support role is not relevant
    assert exp["overall_months"] == 72
    assert exp["per_skill"]["salesforce"]["months"] == 72 and exp["per_skill"]["salesforce"]["recency"] == 1.0
    roles = {r["title"]: r for r in d["roles"]}
    assert roles["Customer Support Agent"]["relevant"] is False and roles["CRM Developer"]["months"] == 72


def test_old_skill_gets_lower_recency(fake_claude):
    fake_claude.answers["skill_match"] = answer()
    old = RESUME.replace("CRM Developer, Beta  Jan 2021 - Present", "CRM Developer, Beta  Jan 2015 - Dec 2020") \
                .replace("Customer Support Agent, Acme  Jan 2015 - Dec 2020", "Customer Support Agent, Acme  Jan 2021 - Present")
    a = answer()
    a["roles"][0]["date_text"], a["roles"][1]["date_text"] = "Jan 2021 - Present", "Jan 2015 - Dec 2020"
    fake_claude.answers["skill_match"] = a
    with SessionLocal() as db:
        d = sm.match_application(db, JOB, old, today=TODAY)
    assert d["experience"]["per_skill"]["salesforce"]["recency"] == 0.6   # 6 years since last use
    assert d["experience"]["per_skill"]["salesforce"]["last_used"] == [2020, 12]


def test_no_dates_falls_back_to_stated_years(fake_claude):
    a = answer(roles=[])
    fake_claude.answers["skill_match"] = a
    with SessionLocal() as db:
        d = sm.match_application(db, JOB, "Salesforce developer with 5 years of experience building flows.",
                                 today=TODAY)
    assert d["experience"]["source"] == "stated" and d["experience"]["overall_months"] == 60


# ---------------------------------------------------------------- outcomes and signals (US5)

def test_outcomes_and_signals_are_verified_and_never_reject(fake_claude):
    a = answer(signals=[{"kind": "stuffing", "reason": "Bulk keywords", "quote": "Platform engineer who automates CRM work for sales teams.", "severity": 3},
                        {"kind": "incoherence", "reason": "Scattered", "quote": "Not in this resume at all, invented.", "severity": 5}])
    d = run(fake_claude, a)
    assert d["outcomes"][0]["verified"]
    assert [s["verified"] for s in d["signals"]] == [True, False]
    r = score_from_matches(d, JOB, {"education": "bachelor"})
    assert r["breakdown"]["deduction"] == 3 and r["breakdown"]["outcomes"] == 5


def test_end_to_end_score_owner_example(fake_claude):
    d = run(fake_claude, answer())
    r = score_from_matches(d, JOB, {"education": "bachelor"})
    b = r["breakdown"]
    assert b["required"] == 50 and b["nice"] == 5           # inferred nice-to-have at half credit
    assert b["experience"] == 20 and not r["knocked_out"]


# ---------------------------------------------------------------- review fixes: dates (FR-013 to FR-016)

def test_invented_date_range_adds_no_months(fake_claude):
    a = answer()
    a["roles"][1]["date_text"] = "Jan 2010 - Present"          # not in the resume
    d = run(fake_claude, a)
    role = {r["title"]: r for r in d["roles"]}["CRM Developer"]
    assert role["dates_verified"] is False
    assert d["experience"]["overall_months"] == 0 and d["experience"]["per_skill"] == {}
    assert score_from_matches(d, JOB, {"education": "bachelor"})["breakdown"]["experience"] == 0


def test_date_range_from_another_line_does_not_verify(fake_claude):
    a = answer()
    a["roles"][1]["date_text"] = "Jan 2015 - Dec 2020"         # in the resume, but on the support role's line
    d = run(fake_claude, a)
    assert {r["title"]: r for r in d["roles"]}["CRM Developer"]["dates_verified"] is False
    assert "salesforce" not in d["experience"]["per_skill"]


def test_real_date_range_verifies_in_other_spelling(fake_claude):
    a = answer()
    a["roles"][1]["date_text"] = "January 2021 – Current"
    d = run(fake_claude, a)
    assert {r["title"]: r for r in d["roles"]}["CRM Developer"]["dates_verified"] is True
    assert d["experience"]["per_skill"]["salesforce"]["months"] == 72


def test_future_end_date_capped_at_today():
    s, e, _, _, last = sm._span("Jan 2025 - Dec 2029", TODAY)
    assert e - s == 24 and last == TODAY.year * 12 + TODAY.month
    assert sm._span("Jan 2027 - Dec 2029", TODAY) is None       # not started yet


def test_year_only_end_is_last_used_in_december():
    span = sm._span("2017 - 2020", TODAY)
    assert span[1] - span[0] == 36                               # months keep year arithmetic
    roles = [{"relevant": True, "dates_verified": True, "skills": ["sql"], "_span": span}]
    ps = sm._experience(roles, ["sql"], "", TODAY)["per_skill"]["sql"]
    assert ps["last_used"] == [2020, 12] and ps["recency"] == 0.6   # 6 years since the end of 2020


def test_stated_years_fallback_only_for_matched_skills(fake_claude):
    masked = ("8 years of experience in sales\nWrote SQL reports on pipeline health every week.\n"
              "B.Tech Commerce 2001 - 2005")
    a = answer(roles=[], skills=[skill("sql", "direct", ["Wrote SQL reports on pipeline health every week."]),
                                 skill("salesforce", "none")])
    fake_claude.answers["skill_match"] = a
    with SessionLocal() as db:
        d = sm.match_application(db, JOB, masked, today=TODAY)
    exp = d["experience"]
    assert exp["source"] == "stated" and exp["overall_months"] == 96
    assert set(exp["per_skill"]) == {"sql"} and exp["per_skill"]["sql"]["source"] == "stated"


def test_stated_years_never_read_from_degree_ranges():
    assert sm.stated_years("B.Tech Computer Science 2010 - 2014\nPython scripting") == 0
    assert sm.stated_years("Over 7+ years in data work") == 7


def test_role_skills_keep_only_matched_job_skills(fake_claude):
    a = answer()
    a["skills"][1] = skill("sql", "direct", ["Expert in SQL query tuning at scale for ten years."])   # discarded
    d = run(fake_claude, a)
    role = {r["title"]: r for r in d["roles"]}["CRM Developer"]
    assert role["skills"] == ["salesforce"] and "sql" not in d["experience"]["per_skill"]


# ---------------------------------------------------------------- review fixes: quotes and entries (FR-008, FR-010)

def test_quote_check_respects_word_boundaries():
    assert not sm.verified("ava developer for", sm._norm("Senior Java developer for banks"))
    assert not sm.verified("C# and Java experience", sm._norm("C# and JavaScript experience daily"))
    assert sm.verified("Java developer for banks", sm._norm("Senior Java developer for banks"))


def test_discard_reasons_are_recorded(fake_claude):
    a = answer()
    a["skills"][1] = skill("sql", "direct", ["Expert in SQL query tuning at scale for ten years.", "PostgreSQL"])
    s = by_skill(run(fake_claude, a))["sql"]
    assert s["type"] == "none" and s["ai_type"] == "direct"
    assert dict(zip(s["discarded"], s["discard_reasons"])) == {
        "Expert in SQL query tuning at scale for ten years.": sm.R_NOT_FOUND, "PostgreSQL": sm.R_TOO_SHORT}


def test_none_entry_keeps_no_quotes(fake_claude):
    a = answer()
    a["skills"][1] = skill("sql", "none", ["Wrote SQL reports on pipeline health in PostgreSQL every week."])
    s = by_skill(run(fake_claude, a))["sql"]
    assert s["type"] == "none" and s["quotes"] == [] and s["discarded"] == []


def test_school_or_employer_only_inference_rejected(fake_claude):
    a = answer()
    a["skills"][2] = skill("data orchestration", "inferred", inferred=["BSc Business, State University"])
    s = by_skill(run(fake_claude, a))["data orchestration"]
    assert s["type"] == "none" and s["discard_reasons"] == [sm.R_ORG_ONLY]
    assert sm._org_only("CRM Developer, Beta") and not sm._org_only(
        "Reduced manual data entry by 40% with automated approval flows.")


@pytest.mark.parametrize("order", [0, 1])
def test_duplicate_entries_keep_best_verified(fake_claude, order):
    a = answer()
    pair = [skill("sql", "direct", ["Wrote SQL reports on pipeline health in PostgreSQL every week."]),
            skill("SQL", "none")]
    a["skills"][1:2] = pair if order == 0 else pair[::-1]
    assert by_skill(run(fake_claude, a))["sql"]["type"] == "direct"


# ---------------------------------------------------------------- review fixes: keyword path (FR-012, FR-012a)

KW_JOB = SimpleNamespace(title="Web", description="", min_years=2, required_skills=["Node.js", "Vue.js"],
                         nice_skills=[".NET"], knockouts=[], education_level="")
NET = {"net": {"key": "net", "name": ".NET", "alt_names": ["dotnet"], "components": []}}


def test_keyword_path_matches_punctuated_names():
    s = by_skill(sm.keyword_match(KW_JOB, "Built APIs in Node.js and SPAs in Vue.js.\nNet revenue grew 20%", TODAY,
                                  composites=NET))
    assert s["node js"]["type"] == "direct" and s["vue js"]["type"] == "direct"
    assert s["net"]["type"] == "none"                            # 'Net revenue' is not .NET
    assert by_skill(sm.keyword_match(KW_JOB, "Services in .NET Core", TODAY, composites=NET))["net"]["type"] == "direct"


def test_keyword_path_uses_composite_alt_names():
    job = SimpleNamespace(title="Ops", description="", min_years=0, required_skills=["kubernetes"], nice_skills=[],
                          knockouts=[], education_level="")
    comps = {"kubernetes": {"key": "kubernetes", "name": "Kubernetes", "alt_names": ["k8s"], "components": []}}
    assert by_skill(sm.keyword_match(job, "Ran k8s clusters for 3 teams", TODAY, comps))["kubernetes"]["type"] == "direct"


def test_keyword_path_skips_education_ranges():
    masked = ("EXPERIENCE\nDeveloper, Acme  Jan 2020 - Dec 2022\nBuilt APIs in Node.js.\n"
              "EDUCATION\nB.Tech Computer Science 2010 - 2014")
    d = sm.keyword_match(KW_JOB, masked, TODAY)
    assert d["experience"]["overall_months"] == 36 and len(d["roles"]) == 1
    assert set(d["experience"]["per_skill"]) == {"node js"}      # vue js not matched, so no months


# ---------------------------------------------------------------- majority voting (ATS_MATCH_VOTES)

def _sequenced(answers):
    import threading
    lock, state = threading.Lock(), {"n": 0}

    def a(prompt, schema):
        with lock:
            i = state["n"]
            state["n"] += 1
        return answers[i % len(answers)]
    return a


def test_majority_of_three_wins(fake_claude, monkeypatch):
    monkeypatch.setenv("ATS_MATCH_VOTES", "3")
    other = answer()
    other["skills"][1] = skill("sql", "none")
    fake_claude.answers["skill_match"] = _sequenced([answer(), other, answer()])
    with SessionLocal() as db:
        d = sm.match_application(db, JOB, RESUME, today=TODAY)
    assert len([c for c in fake_claude.calls if c["step"] == "skill_match"]) == 3
    s = by_skill(d)["sql"]
    assert d["votes"] == 3 and s["type"] == "direct" and s["agreed"] == 2


def test_vote_tie_goes_to_lower_type(fake_claude, monkeypatch):
    monkeypatch.setenv("ATS_MATCH_VOTES", "3")
    inferred, none = answer(), answer()
    inferred["skills"][1] = skill("sql", "inferred",
                                  inferred=["Wrote SQL reports on pipeline health in PostgreSQL every week."])
    none["skills"][1] = skill("sql", "none")
    fake_claude.answers["skill_match"] = _sequenced([answer(), inferred, none])
    with SessionLocal() as db:
        d = sm.match_application(db, JOB, RESUME, today=TODAY)
    assert by_skill(d)["sql"]["type"] == "none"


def test_failed_runs_are_left_out(fake_claude, monkeypatch):
    monkeypatch.setenv("ATS_MATCH_VOTES", "3")
    fake_claude.answers["skill_match"] = _sequenced([ClaudeError("rate", "rate_limited"), answer(), answer()])
    with SessionLocal() as db:
        d = sm.match_application(db, JOB, RESUME, today=TODAY)
    assert d["method"] == "ai" and d["votes"] == 2


def test_all_runs_fail_uses_keywords(fake_claude, monkeypatch):
    monkeypatch.setenv("ATS_MATCH_VOTES", "3")
    fake_claude.answers["skill_match"] = ClaudeError("down", "failed")
    with SessionLocal() as db:
        d = sm.match_application(db, JOB, RESUME, today=TODAY)
    assert d["method"] == "keyword" and len(fake_claude.calls) == 3


def test_votes_off_makes_one_call(fake_claude, monkeypatch):
    monkeypatch.setenv("ATS_MATCH_VOTES", "1")
    d = run(fake_claude, answer())
    assert d["votes"] == 1 and len(fake_claude.calls) == 1


def test_seeded_library_does_not_match_net_revenue_or_titles():
    """Verifier leftovers: '.NET' alias folded to 'net' matched 'Net revenue'; a long title line passed as evidence."""
    from app.db import SessionLocal
    from app import skill_library
    with SessionLocal() as db:
        skill_library.seed_if_empty(db)
        db.commit()
        comps = {c["key"]: c for c in skill_library.composites_for(db, ["c#"])}
    assert "net" not in comps["c#"]["alt_names"]
    job = SimpleNamespace(title="Dev", description="", min_years=0, required_skills=["c#"], nice_skills=[],
                          knockouts=[], education_level="")
    d = sm.keyword_match(job, "Net revenue grew 20% this year.", today=TODAY, composites=comps)
    assert d["skills"][0]["type"] == "none"
    assert sm._org_only("Senior Engineer at Google Cloud Platform Team")
    assert not sm._org_only("Designed the event pipeline that processes 2 TB a day for the platform team")
