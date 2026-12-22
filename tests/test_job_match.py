"""Close subject matching (specs/009 US4). Pure rules: no database, no network."""
from dataclasses import dataclass

from app import job_match


@dataclass
class J:
    id: int
    title: str


JOBS = [J(1, "Machine Learning Engineer"), J(2, "Full Stack Developer"), J(3, "Data Scientist"),
        J(4, "Data Engineer"), J(5, "AI/ML Intern"), J(6, "Frontend Developer"), J(7, "Product Manager"),
        J(8, "QA Analyst"), J(9, "DevOps Engineer"), J(10, "Backend Developer")]


def best(subject, jobs=JOBS):
    m = job_match.match(subject, jobs)
    return (m.job.title, m.kind) if m else None


# ---- Story 4 acceptance scenarios ----

def test_short_forms_match():
    assert best("ML Engg application") == ("Machine Learning Engineer", "close")


def test_joined_words_match():
    assert best("Fullstack dev resume") == ("Full Stack Developer", "close")


def test_one_letter_typo_matches():
    assert best("Data Scientst") == ("Data Scientist", "close")


def test_ai_intern_still_matches_as_before():
    assert best("AI intern") == ("AI/ML Intern", "exact")


def test_closer_match_beats_a_looser_one_on_an_exact_tie():
    # "data" is exact for both jobs; the typo word decides, so the match is labelled close.
    assert best("Data Scientst") == ("Data Scientist", "close")


def test_nothing_close_is_no_match():
    assert best("Question about parking at the office") is None


# ---- the rules ----

def test_typo_rule_needs_five_letters():
    assert job_match.one_edit("scientst", "scientist")
    assert not job_match._close_to("roel", "role")           # under 5 letters: no typo matching
    assert best("Prodct Manager") == ("Product Manager", "close")


def test_swapped_neighbours_count_as_one_edit():
    assert job_match.one_edit("enigneer", "engineer")
    assert not job_match.one_edit("engineer", "reenigne")


def test_split_words_meet_joined_title():
    assert best("Front end dev") == ("Frontend Developer", "close")
    assert best("Dev Ops engineer role") == ("DevOps Engineer", "close")


def test_sr_is_ignored_like_senior():
    assert best("Sr Backend Developer") == ("Backend Developer", "exact")
    assert best("Sr Backend Dev") == ("Backend Developer", "close")


def test_a_phrase_and_its_short_form_are_one_term():
    assert best("Machine learning intern") == ("AI/ML Intern", "close")
    assert best("Machine Learning Engineer application") == ("Machine Learning Engineer", "exact")


def test_same_answer_every_time():
    assert {best("ML Engg application") for _ in range(20)} == {("Machine Learning Engineer", "close")}


def test_ties_go_to_the_lowest_job_id():
    jobs = [J(7, "Cloud Engineer"), J(3, "Site Engineer")]
    assert job_match.match("Engineer", jobs).job.id == 3


# ---- SC-006: close subjects, at least 90% to the intended job ----

CLOSE_SET = [
    # short forms
    ("ML Engg", "Machine Learning Engineer"), ("ML eng application", "Machine Learning Engineer"),
    ("Sr Full Stack Dev", "Full Stack Developer"), ("PM role", "Product Manager"),
    ("Frontend dev", "Frontend Developer"), ("Backend devs", "Backend Developer"),
    ("Machine learning intern", "AI/ML Intern"),
    # joined or split words
    ("Fullstack developer", "Full Stack Developer"), ("Full-stack dev", "Full Stack Developer"),
    ("Front end developer", "Frontend Developer"), ("Back end developer", "Backend Developer"),
    ("Dev ops engineer", "DevOps Engineer"), ("Quality assurance analyst", "QA Analyst"),
    # one-letter typos
    ("Data Scientst", "Data Scientist"), ("Data Sceintist", "Data Scientist"),
    ("Machne Learning Engineer", "Machine Learning Engineer"), ("Full Stack Develper", "Full Stack Developer"),
    ("Prodcut Manager", "Product Manager"), ("Frontend Developr", "Frontend Developer"),
    ("QA Analsyt", "QA Analyst"), ("DevOps Enginer", "DevOps Engineer"),
]


def test_close_set_hits_at_least_90_percent():
    assert len(CLOSE_SET) >= 20
    hits = sum(1 for subject, want in CLOSE_SET if (best(subject) or (None,))[0] == want)
    assert hits / len(CLOSE_SET) >= 0.9, [(s, best(s)) for s, w in CLOSE_SET if (best(s) or (None,))[0] != w]


# ---- FR-004d: an exact match today moves only to a job that covers more of its terms ----

def _old_rule(subject, jobs):
    """The rule before spec 009: most shared words, first job in id order on a tie."""
    subj = job_match.exact_words(subject)
    best_job, best_n = None, 0
    for j in sorted(jobs, key=lambda j: j.id):
        n = len(subj & job_match.exact_words(j.title))
        if n > best_n:
            best_job, best_n = j, n
    return best_job


EXACT_SET = ["Application for Machine Learning Engineer", "Full Stack Developer resume", "Data Scientist CV",
             "Data Engineer role", "AI/ML Intern application", "Frontend Developer", "Product Manager - Jane",
             "QA Analyst position", "DevOps Engineer application", "Backend Developer opening",
             "Internship: AI", "Senior Data Engineer", "Machine Learning Intern"]


def test_exact_matches_move_only_to_a_job_covering_more_terms():
    for subject in EXACT_SET:
        old = _old_rule(subject, JOBS)
        new = job_match.match(subject, JOBS)
        assert new is not None, subject
        if old is not None and new.job is not old:
            assert job_match.score(subject, new.job.title)[0] > job_match.score(subject, old.title)[0], subject


def test_most_exact_matches_keep_their_job():
    kept = sum(1 for s in EXACT_SET if job_match.match(s, JOBS).job is _old_rule(s, JOBS))
    assert kept >= len(EXACT_SET) - 2
