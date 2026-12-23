import re
from pathlib import Path

LOGO_FILE = Path(__file__).parent.parent / "cr-final-logo.svg"
NAVY, TILE = "#16193A", "#ffffff"


def _src() -> str:
    s = LOGO_FILE.read_text(encoding="utf-8")
    return re.sub(r"<\?xml[^>]*\?>|<!--.*?-->", "", s, flags=re.S).strip()


def wordmark() -> str:
    return _src()


def _mark_group() -> str:
    s = _src()
    style = re.search(r"<style.*?</style>", s, flags=re.S).group(0)
    group = s[s.rfind("<g>"): s.rfind("</svg>")]
    return style + group


def mark() -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 380 235">'
            + _mark_group() + "</svg>")


def favicon(recruiter: bool = False) -> str:
    dot = '<circle cx="352" cy="48" r="26" fill="#2a4a8b" stroke="#ffffff" stroke-width="10"/>' if recruiter else ""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400">'
            f'<rect x="4" y="4" width="392" height="392" rx="88" fill="{TILE}" stroke="#e1e4eb" stroke-width="8"/>'
            '<svg x="8" y="81" width="384" height="238" viewBox="0 0 380 235">' + _mark_group() + "</svg>"
            + dot + "</svg>")
