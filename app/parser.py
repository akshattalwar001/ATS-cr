import re
from pathlib import Path

SKILL_ALIASES = {
    "javascript": ["javascript", "js", "ecmascript"],
    "typescript": ["typescript", "ts"],
    "python": ["python"],
    "java": ["java"],
    "c#": ["c#", "csharp", ".net", "dotnet"],
    "sql": ["sql", "postgresql", "postgres", "mysql", "sqlite"],
    "react": ["react", "reactjs", "react.js"],
    "node": ["node", "nodejs", "node.js"],
    "aws": ["aws", "amazon web services"],
    "docker": ["docker", "containers"],
    "kubernetes": ["kubernetes", "k8s"],
    "git": ["git", "github", "gitlab"],
    "excel": ["excel", "spreadsheets"],
    "communication": ["communication", "stakeholder"],
    "sales": ["sales", "business development"],
    "recruiting": ["recruiting", "recruitment", "talent acquisition", "sourcing"],
    "accounting": ["accounting", "bookkeeping", "gaap"],
    "marketing": ["marketing", "seo", "campaigns"],
    "figma": ["figma"],
    "ux": ["ux", "user experience", "usability"],
    "machine learning": ["machine learning", "ml", "deep learning"],
    # AI engineering
    "llm": ["llm", "llms", "large language model", "large language models", "gpt", "claude",
            "openai", "anthropic", "gemini", "llama"],
    "rag": ["rag", "retrieval augmented generation", "retrieval-augmented generation",
            "vector database", "vector db", "embeddings", "pinecone", "faiss", "chromadb"],
    "prompt engineering": ["prompt engineering", "prompt design", "prompting"],
    "agents": ["agentic", "ai agents", "ai agent", "langgraph", "crewai", "autogen", "multi-agent"],
    "langchain": ["langchain", "llamaindex", "llama index"],
    # Web
    "rest api": ["rest api", "rest apis", "restful", "fastapi", "flask", "django", "express"],
    # Cloud and DevOps
    "cloud": ["aws", "amazon web services", "azure", "gcp", "google cloud"],
    "azure": ["azure"],
    "gcp": ["gcp", "google cloud"],
    "ci/cd": ["ci/cd", "ci cd", "continuous integration", "github actions", "jenkins",
              "gitlab ci", "azure devops"],
    "terraform": ["terraform", "infrastructure as code", "iac"],
    "monitoring": ["monitoring", "prometheus", "grafana", "cloudwatch", "datadog", "observability"],
    "testing": ["testing", "pytest", "unit tests", "unit testing", "jest"],
}

EDU_RANK = {"": 0, "highschool": 1, "bachelor": 2, "master": 3, "phd": 4}
EDU_PATTERNS = [
    ("phd", r"\b(ph\.?d|doctorate|doctoral)\b"),
    ("master", r"\b(master'?s?|m\.?sc|m\.?s\.?|mba|m\.?tech)\b"),
    ("bachelor", r"\b(bachelor'?s?|b\.?sc|b\.?s\.?|b\.?a\.?|b\.?e\.?|b\.?tech|undergraduate degree)\b"),
]

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{8,}\d)")
YEARS_RE = re.compile(r"(\d{1,2})(?:\.\d)?\s*\+?\s*(?:years|yrs)", re.I)
RANGE_RE = re.compile(r"((?:19|20)\d{2})\s*[-–to]+\s*((?:19|20)\d{2}|present|current)", re.I)


def extract_text(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext in (".pdf", ".docx"):
        # Visible text only: hidden keywords (white, tiny or off-page text) must not raise a score.
        from .screening import document
        return document.visible_text(path)
    if ext in (".txt", ".md"):
        return Path(path).read_text(errors="ignore")
    if ext in (".jpg", ".jpeg"):  # recruiter uploads only (specs/010): local OCR, never an AI
        from . import ocr
        return ocr.image_text(path)
    raise ValueError(f"Unsupported resume type: {ext}")


def _skill_in_text(skill: str, text: str) -> bool:
    key = skill.lower().strip()
    names = SKILL_ALIASES.get(key, [key])
    for n in names:
        if re.search(r"(?<![\w+#])" + re.escape(n) + r"(?![\w+#])", text, re.I):
            return True
    return False


def estimate_years(text: str) -> float:
    """Years of experience from dated ranges (merged so overlaps count once) or a stated "N years".

    Month-level ranges ("Jan 2018 - Dec 2021", "05/2022 - Present") count whole months, end month included,
    using the same date tokens as the timeline check. Year-only ranges ("2015 - 2020") keep year arithmetic.
    """
    from datetime import date

    from .screening.timeline import RANGE_RE as DATED_RANGE_RE, _parse_tok
    today = date.today()
    spans = []   # (start, end) in months; end exclusive
    for a, b in DATED_RANGE_RE.findall(text):
        start = _parse_tok(a)
        if start is None:
            continue
        sy, sm = start
        if b.strip().lower() in ("present", "current", "now", "ongoing", "till date"):
            end = (today.year, today.month) if sm else (today.year, None)
        else:
            end = _parse_tok(b)
            if end is None:
                continue
        ey, em = end
        if sm and em:
            s_idx, e_idx = sy * 12 + sm - 1, ey * 12 + em        # whole months, end month included
        else:
            s_idx, e_idx = sy * 12, ey * 12                       # year-only: year arithmetic, as before
        if e_idx >= s_idx:
            spans.append((s_idx, e_idx))
    merged = 0
    last_end = None
    for s_, e_ in sorted(spans):
        if last_end is None or s_ > last_end:
            merged += e_ - s_
            last_end = e_
        elif e_ > last_end:
            merged += e_ - last_end
            last_end = e_
    merged = round(merged / 12, 1)
    stated = [int(m) for m in YEARS_RE.findall(text)]
    return float(max([merged] + stated)) if (merged or stated) else 0.0


def detect_education(text: str) -> str:
    best = ""
    for level, pat in EDU_PATTERNS:
        if re.search(pat, text, re.I) and EDU_RANK[level] > EDU_RANK[best]:
            best = level
    return best


def parse_resume(text: str) -> dict:
    email = EMAIL_RE.search(text)
    phone = PHONE_RE.search(text)
    skills = sorted(k for k in SKILL_ALIASES if _skill_in_text(k, text))
    return {
        "email": email.group(0) if email else "",
        "phone": phone.group(0).strip() if phone else "",
        "skills": skills,
        "years_experience": estimate_years(text),
        "education": detect_education(text),
        "word_count": len(text.split()),
    }


def mask_identity(text: str, name: str = "", email: str = "", phone: str = "") -> str:
    """Remove identity fields before scoring so they can't influence the result."""
    out = text
    for token in filter(None, [name, email, phone]):
        out = out.replace(token, "[REDACTED]")
    for part in (name or "").split():
        if len(part) > 2:
            out = re.sub(re.escape(part), "[REDACTED]", out, flags=re.I)
    out = EMAIL_RE.sub("[REDACTED]", out)
    out = PHONE_RE.sub("[REDACTED]", out)
    out = re.sub(r"(?im)^\s*(gender|sex|age|date of birth|dob|nationality|marital status)\s*:.*$", "", out)
    return out
