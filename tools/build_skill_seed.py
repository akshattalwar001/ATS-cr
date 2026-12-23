"""Build app/data/skill_seed.json, the starting composite-skill library (specs/012, research R2).

    python tools/build_skill_seed.py            # network: asks the ESCO API, then cleans
    python tools/build_skill_seed.py --offline  # no network: re-cleans the committed file with the rules below

The app never calls ESCO; it reads the committed JSON. Contains information from ESCO, the European Skills,
Competences, Qualifications and Occupations classification (https://esco.ec.europa.eu), reused under the
European Commission's reuse policy.

For each term: today's keyword aliases (app.parser.SKILL_ALIASES), plus ESCO's concept only when it is the same
skill: its preferred label (without a bracketed note) or one of its alternative labels equals the term, and the
term is not in REJECT_ESCO (concepts checked by hand and found to be another skill, e.g. "rust" -> corrosion,
"agile" -> ICT project management methodologies with PRINCE2 and waterfall). From an accepted concept we keep only
alternative labels that name the same skill (the term plus version numbers or qualifiers such as "computer
programming"; KEEP_ESCO_ALTS by hand) and its narrower skills as components. CURATED_COMPONENTS adds hand-written
components for broad skills. Names are folded exactly as app.skill_library.fold does, a name belongs to one skill
only (another skill's key is never an alternative name; a shared alternative stays with the more specific skill),
and MOVE_ALTS gives a wording to the skill it really names (postgres -> postgresql, not sql). Entries left without
components (e.g. most single tools) get them proposed by gate 1 the first time a job uses them.
"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.parser import SKILL_ALIASES  # noqa: E402
from app.skill_library import fold  # noqa: E402  (the app's own fold, so seeded names match lookups exactly)
from app.skill_library import check_two_levels

API = "https://ec.europa.eu/esco/api"
OUT = ROOT / "app" / "data" / "skill_seed.json"

# Skills used by the demo and eval jobs that are not keyword aliases yet, plus common ICT and business skills.
EXTRA = [
    "airflow", "css", "go", "linux", "pytorch", "rest", "security", "selenium", "spark", "spring", "html",
    "postgresql", "mysql", "mongodb", "redis", "kafka", "dbt", "snowflake", "tableau", "power bi", "data analysis",
    "data visualisation", "statistics", "deep learning", "natural language processing", "computer vision",
    "tensorflow", "pandas", "scala", "rust", "c++", "php", "ruby", "swift", "kotlin", "android", "ios",
    "graphql", "microservices", "devops", "ansible", "jenkins", "github actions", "agile", "scrum",
    "project management", "product management", "stakeholder management", "negotiation", "customer service",
    "salesforce", "hubspot", "sap", "seo", "content marketing", "copywriting", "financial analysis",
    "bookkeeping", "payroll", "talent acquisition", "user research", "wireframing", "prototyping",
    "information security", "network administration", "cloud computing", "api design", "unit testing",
]

# ESCO's top hit for these terms is a different concept (checked by hand): no ESCO link, labels or components.
REJECT_ESCO = {
    "agents",              # talent agents
    "agile", "scrum",      # ICT project management methodologies (narrower: waterfall, PRINCE2, spiral ...)
    "bookkeeping",         # the accounting concept, already on "accounting"
    "data analysis",       # statistics
    "financial analysis",  # financial analysis on price strategies
    "linux",               # Kali Linux
    "marketing",           # adapt to change in marketing
    "negotiation",         # political negotiation
    "product management",  # production planning (manufacturing)
    "react",               # react to emergency situations
    "rest",                # rest and activity
    "rust",                # remove rust from vehicles
    "sales",               # sales argumentation
    "spring",              # mechanical springs
    "testing",             # levels of software testing
}

# ESCO alternative labels that are the same skill although the rule below would not keep them.
KEEP_ESCO_ALTS = {"ecmascript", "apple ios", "sap erp", "sap r/3", "sap r3", "sap s/4 hana"}

# Words that may surround the term in an alternative label that still names the same skill.
QUALIFIERS = {"computer", "programming", "prog", "lang", "language", "mobile", "operating", "system", "systems",
              "ci", "continuous", "integration", "server", "clientside", "serverside", "client", "side",
              "development", "technologies", "technology", "services"}

# A wording that names another skill in the library goes to that skill.
MOVE_ALTS = {"postgres": "postgresql"}

# Hand-written components for broad skills: the narrower skills a resume may show instead of the skill's name.
CURATED_COMPONENTS = {
    "accounting": ["bookkeeping", "financial statements", "reconciliation", "accounts payable",
                   "accounts receivable", "gaap"],
    "agents": ["tool calling", "agent orchestration", "agent memory", "multi agent systems", "langgraph"],
    "agile": ["scrum", "kanban", "sprint planning", "user stories", "retrospectives", "iterative development"],
    "aws": ["ec2", "s3", "lambda", "iam", "cloudformation", "rds"],
    "azure": ["azure functions", "azure active directory", "azure kubernetes service", "azure blob storage",
              "azure devops"],
    "ci/cd": ["github actions", "gitlab ci", "jenkins", "azure devops", "build pipelines", "deployment automation"],
    "cloud": ["aws", "azure", "gcp", "cloud computing"],
    "data analysis": ["data cleaning", "exploratory data analysis", "sql", "statistics", "data visualisation"],
    "devops": ["ci/cd", "infrastructure as code", "docker", "kubernetes", "monitoring"],
    "docker": ["dockerfiles", "docker compose", "container images"],
    "gcp": ["bigquery", "google kubernetes engine", "cloud run", "cloud storage", "cloud functions"],
    "information security": ["access control", "vulnerability management", "threat modelling",
                             "incident response", "encryption"],
    "kubernetes": ["helm", "kubectl", "pods and deployments", "kubernetes networking"],
    "llm": ["prompt engineering", "fine tuning", "rag", "llm evaluation"],
    "machine learning": ["supervised learning", "unsupervised learning", "feature engineering", "model evaluation",
                         "deep learning"],
    "marketing": ["seo", "content marketing", "campaigns", "email marketing", "marketing analytics"],
    "monitoring": ["metrics", "logging", "alerting", "dashboards", "tracing"],
    "product management": ["product roadmap", "product discovery", "requirements gathering", "prioritisation",
                           "user research"],
    "project management": ["project planning", "scheduling", "risk management", "budgeting",
                           "stakeholder management"],
    "rag": ["embeddings", "vector database", "retrieval", "chunking", "reranking"],
    "recruiting": ["sourcing", "screening", "interviewing", "talent acquisition", "offer management"],
    "sales": ["prospecting", "lead qualification", "negotiation", "account management", "pipeline management"],
    "salesforce": ["salesforce administration", "salesforce flow", "apex", "lightning web components", "soql",
                   "salesforce access management"],
    "scrum": ["sprint planning", "daily stand ups", "sprint reviews", "sprint retrospectives",
              "backlog refinement"],
    "security": ["access control", "vulnerability management", "threat modelling", "incident response",
                 "encryption"],
    "sql": ["query tuning", "indexing", "stored procedures", "postgresql", "mysql", "sqlite"],
    "statistics": ["hypothesis testing", "regression analysis", "probability"],
    "testing": ["unit testing", "integration testing", "test automation", "pytest", "jest"],
    "ux": ["user research", "wireframing", "prototyping", "usability testing", "interaction design"],
}

_VERSION = re.compile(r"^(v?\d+(\.\d+)*[a-z]?|\d+k)$")


def our_aliases(term: str) -> set[str]:
    # Aliases starting with "." (".net") fold to ordinary words ("net") that would match "Net revenue": skip them.
    return {fold(a) for a in SKILL_ALIASES.get(term, []) if not a.startswith(".")} - {fold(term), ""}


def same_skill_label(term: str, label: str) -> bool:
    """True when an ESCO label names the term itself: the term's words plus versions, plurals or QUALIFIERS."""
    label = fold(label)
    if label in (term, term + "s") or label in KEEP_ESCO_ALTS:
        return True
    tw = term.split()
    words = label.split()
    for i in range(len(words) - len(tw) + 1):
        if words[i:i + len(tw)] == tw:
            rest = words[:i] + words[i + len(tw):]
            break
    else:
        # "python3", "php5": the term glued to a version number
        return len(tw) == 1 and len(words) == 1 and bool(re.fullmatch(rf"{re.escape(term)}\d+", label))
    return bool(rest) and all(w in QUALIFIERS or _VERSION.match(w) for w in rest)


def clean_entry(term: str, esco_uri: str, esco_labels: list[str], narrower: list[str]) -> dict:
    key = fold(term)
    entry = {"key": key, "name": term, "alt_names": set(our_aliases(term)), "components": [], "esco_uri": "",
             "source": "seed"}
    if esco_uri and key not in REJECT_ESCO:
        entry["esco_uri"] = esco_uri
        entry["alt_names"] |= {fold(x) for x in esco_labels if same_skill_label(key, x) and len(fold(x)) <= 60}
        entry["components"] = [fold(n) for n in narrower if fold(n)][:12]
    entry["components"] = list(dict.fromkeys([*entry["components"], *CURATED_COMPONENTS.get(key, [])]))[:20]
    entry["alt_names"] -= {key, ""}
    return entry


def finalize(entries: list[dict]) -> list[dict]:
    """One owner per name: drop other skills' keys, apply MOVE_ALTS, give a shared alternative to the skill with
    the fewest alternative names (the more specific one; ties by key)."""
    keys = {e["key"] for e in entries}
    by_key = {e["key"]: e for e in entries}
    for e in entries:
        e["alt_names"] = {a for a in e["alt_names"] if a not in keys and MOVE_ALTS.get(a, e["key"]) == e["key"]}
    for alt, owner in MOVE_ALTS.items():
        if owner in by_key:
            by_key[owner]["alt_names"].add(alt)
    owners: dict[str, list[dict]] = {}
    for e in entries:
        for a in e["alt_names"]:
            owners.setdefault(a, []).append(e)
    for a, es in owners.items():
        if len(es) > 1:
            keep = min(es, key=lambda e: (len(e["alt_names"]), e["key"]))
            for e in es:
                if e is not keep:
                    e["alt_names"].discard(a)
    for e in entries:
        e["alt_names"] = sorted(e["alt_names"])[:25]
        # A wording of the skill itself is an alternative name, not a part of it.
        e["components"] = [c for c in e["components"] if c != e["key"] and c not in e["alt_names"]]
    return sorted(entries, key=lambda e: e["key"])


def two_levels(entries: list[dict]) -> list[dict]:
    """specs/013: an entry that is a part of another has no parts of its own, so the seed holds no chain."""
    names = {}
    for e in entries:
        for a in e["alt_names"]:
            names.setdefault(a, e["key"])
    for e in entries:
        names[e["key"]] = e["key"]
    inner = {names[c] for e in entries for c in e["components"] if c in names and names[c] != e["key"]}
    for e in entries:
        e["components"] = [] if e["key"] in inner else [c for c in e["components"] if names.get(c) != e["key"]]
    problems = check_two_levels({e["key"]: e for e in entries})
    if problems:
        raise SystemExit("The seed breaks the two-level rule:\n" + "\n".join(problems))
    return entries


def write(entries: list[dict]) -> None:
    entries = two_levels(entries)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "attribution": "Contains information from ESCO (https://esco.ec.europa.eu), reused under the European "
                       "Commission's reuse policy, plus the ATS's own keyword aliases and hand-written components.",
        "built": time.strftime("%Y-%m-%d"), "skills": entries}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8")


def esco_skill(client, term: str) -> dict | None:
    r = client.get(f"{API}/search", params={"text": term, "type": "skill", "language": "en", "limit": 3})
    if r.status_code != 200:
        return None
    for hit in (r.json().get("_embedded") or {}).get("results") or []:
        res = client.get(f"{API}/resource/skill", params={"uri": hit["uri"], "language": "en"})
        if res.status_code != 200:
            continue
        d = res.json()
        pref = d.get("title") or ""
        alts = (d.get("alternativeLabel") or {}).get("en") or []
        # The same skill only: the preferred label (bracketed note removed) or an alternative label IS the term.
        if fold(re.sub(r"\(.*?\)", "", pref)) != term and not any(fold(x) == term for x in alts):
            continue
        narrower = [x.get("title", "") for x in (d.get("_links") or {}).get("narrowerSkill") or []]
        return {"uri": hit["uri"], "labels": [pref, *alts], "narrower": [n for n in narrower if n][:12]}
    return None


def build_online() -> int:
    import httpx
    terms = sorted({fold(t) for t in SKILL_ALIASES} | {fold(t) for t in EXTRA})
    entries, hits = [], 0
    with httpx.Client(timeout=30, headers={"User-Agent": "ats-skill-seed/1.0"}) as client:
        for term in terms:
            try:
                e = esco_skill(client, term)
            except httpx.HTTPError:
                e = None
            hits += bool(e)
            entries.append(clean_entry(term, e["uri"] if e else "", e["labels"] if e else [],
                                       e["narrower"] if e else []))
            time.sleep(0.2)
    write(finalize(entries))
    print(f"{len(entries)} skills, {hits} matched to ESCO -> {OUT}")
    return 0


def build_offline() -> int:
    """Re-clean the committed file without the network: its alternative names that are not our own aliases are
    treated as the ESCO labels and its components as ESCO's narrower skills, then the same rules apply."""
    old = json.loads(OUT.read_text(encoding="utf-8"))["skills"]
    entries = []
    for s in old:
        term = fold(s["key"])
        esco_labels = [a for a in s.get("alt_names", []) if fold(a) not in our_aliases(term)]
        narrower = [c for c in s.get("components", []) if c not in CURATED_COMPONENTS.get(term, [])]
        entries.append(clean_entry(term, s.get("esco_uri", ""), esco_labels, narrower))
    write(finalize(entries))
    print(f"{len(entries)} skills re-cleaned offline -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(build_offline() if "--offline" in sys.argv else build_online())
