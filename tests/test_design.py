"""The redesign changes how pages look, never what they can do (specs/015).

`tests/data/ui_baseline.json` holds every form, field and link the templates had before the redesign, and the
legal wording that must not change. Regenerate it only when a later feature changes a form on purpose:
    python tests/test_design.py --write-baseline
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "app" / "templates"
BASELINE = ROOT / "tests" / "data" / "ui_baseline.json"
CSS = ROOT / "app" / "static" / "style.css"

# Templates that together make up one part of the product: markup may move inside a group, never out of it.
GROUPS = {
    "shell": ["app.html", "base.html", "_nav.html"],
    "dashboard": ["dashboard.html", "_upload_panel.html"],
    "candidate_list": ["candidates.html"],
    "candidate": ["application.html", "application/*.html"],
    "job_form": ["job_form.html"],
    "public": ["careers.html", "job.html"],
    "interview_room": ["interview/room.html", "interview/_poll.html"],
    "interviews": ["interview/list.html", "interview/new.html", "interview/report.html", "interview/_macros.html"],
    "other": ["login.html", "shortlisted.html", "screening_queue.html", "run.html", "run_body.html", "audit.html",
              "quality.html", "skills.html", "skills_cleanup.html"],
}


def _sources(patterns) -> str:
    files = [f for p in patterns for f in sorted(TEMPLATES.glob(p))]
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def _attr(tag: str, name: str) -> str:
    m = re.search(rf'(?<![\w-]){name}="((?:{{%.*?%}}|{{{{.*?}}}}|[^"])*)"', tag, re.S)
    return m.group(1) if m else ""


TAG = r"<{name}\b(?:{{%.*?%}}|{{{{.*?}}}}|\"(?:{{%.*?%}}|{{{{.*?}}}}|[^\"])*\"|[^>])*>"


def _tags(src: str, name: str) -> list[str]:
    return re.findall(TAG.format(name=name), src, re.S)


def inventory(src: str) -> dict:
    forms = {f"{_attr(t, 'method') or 'get'} {_attr(t, 'action')}" for t in _tags(src, "form")}
    fields = set()
    for el in ("input", "select", "textarea", "button"):
        for t in _tags(src, el):
            if _attr(t, "name"):
                fields.add(f"{_attr(t, 'name')}={_attr(t, 'value')}" if el == "button" else _attr(t, "name"))
            if _attr(t, "formaction"):
                forms.add(f"formaction {_attr(t, 'formaction')}")
    links = {_attr(t, "href") for t in _tags(src, "a") if _attr(t, "href")}
    links |= set(re.findall(r'\blink\("([^"]+)"', src))  # the menu is built by a macro
    return {"forms": sorted(forms), "fields": sorted(fields), "links": sorted(links)}


def locked_texts() -> dict:
    """Consent and notice wording (FR-014), with markup and spacing ignored."""
    def flat(s):
        return " ".join(re.sub(r"<[^>]+>", " ", s).split())

    careers = _sources(["careers.html"])
    job = _sources(["job.html"])
    notice = re.search(r"<p[^>]*>(\s*Software helps us.*?)</p>", careers, re.S)
    boxes = re.findall(r'<input type="checkbox" name="(consent|consider_other_roles)"[^>]*>\s*<span>(.*?)</span>\s*</label>',
                       job, re.S)
    out = {"careers_screening_notice": flat(notice.group(1)) if notice else ""}
    out.update({name: flat(text) for name, text in boxes})
    from app.interview.notice import notice_text
    out["interview_notice"] = flat(notice_text(False))
    out["interview_notice_personalised"] = flat(notice_text(True))
    return out


def build_baseline() -> dict:
    return {"groups": {name: inventory(_sources(p)) for name, p in GROUPS.items()}, "texts": locked_texts()}


def _baseline() -> dict:
    return json.loads(BASELINE.read_text(encoding="utf-8"))


def test_nothing_a_page_could_do_is_lost():
    """FR-019: every form, field and link from before is still in the same part of the product."""
    missing = []
    for name, before in _baseline()["groups"].items():
        now = inventory(_sources(GROUPS[name]))
        for kind, items in before.items():
            missing += [f"{name}: {kind} {item}" for item in items if item not in now[kind]]
    assert not missing, "\n".join(missing)


def test_consent_and_notice_wording_is_unchanged():
    before, now = _baseline()["texts"], locked_texts()
    assert len(before) >= 4 and all(before.values())
    assert now == before


def _tokens(text: str) -> dict:
    return {k: v.upper() for k, v in re.findall(r"(--[\w-]+):\s*(#[0-9A-Fa-f]{6})\b", text)}


def _contrast(a: str, b: str) -> float:
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_tokens_match_the_design_guide():
    css = _tokens(CSS.read_text(encoding="utf-8"))
    guide = (ROOT / "design-system" / "ats" / "MASTER.md").read_text(encoding="utf-8")
    checked = 0
    for row in re.findall(r"^\| (`--.*?) \|", guide.split("## Colour tokens")[1].split("## Type")[0], re.M):
        line = next(x for x in guide.splitlines() if x.startswith(f"| {row} |"))
        for name, value in zip(re.findall(r"--[\w-]+", row), re.findall(r"#[0-9A-Fa-f]{6}", line.split("|")[2])):
            assert css[name] == value.upper(), name
            checked += 1
    assert checked > 20


def test_colour_pairs_are_readable():
    """FR-017: text at least 4.5:1, outlines and meter fills at least 3:1."""
    t = _tokens(CSS.read_text(encoding="utf-8"))
    for text in ["--ink", "--muted", "--dim", "--focus"]:
        for ground in ["--bg", "--surface", "--sunk", "--info-bg"]:
            assert _contrast(t[text], t[ground]) >= 4.5, (text, ground)
    for kind in ["ok", "warn", "bad"]:
        for ground in [f"--{kind}-bg", "--surface", "--bg"]:
            assert _contrast(t[f"--{kind}"], t[ground]) >= 4.5, (kind, ground)
        assert _contrast(t[f"--{kind}-fill"], t["--sunk"]) >= 3, kind
    for button in ["--action", "--action-hover"]:
        assert _contrast(t["--on-action"], t[button]) >= 4.5, button
    for ground in ["--surface", "--bg"]:
        assert _contrast(t["--field-line"], t[ground]) >= 3, ground


def test_pages_contact_no_new_outside_host():
    src = _sources(["*.html", "*/*.html"]) + CSS.read_text(encoding="utf-8")
    loaded = re.findall(r"(?:<link[^>]+href|<script[^>]+src|<img[^>]+src|url\()\s*=?\s*[\"']?(?:https?:)?//([\w.-]+)", src)
    assert set(loaded) <= {"fonts.googleapis.com", "fonts.gstatic.com"}, loaded


def test_narrow_menu_has_every_destination_and_sign_out():
    """FR-016: the same menu file sits in the sidebar and in a <details> menu that needs no scripting."""
    app = _sources(["app.html"])
    menu = re.search(r"<details\b.*?</details>", app, re.S).group(0)
    assert '"_nav.html"' in menu and app.count('"_nav.html"') == 2
    assert "/logout" in menu


def test_demo_reset_still_needs_the_word():
    page = _sources(["dashboard.html"])
    assert "RESET" in page and 'name="confirm"' in page


def test_nothing_is_left_from_the_old_look():
    """SC-001: no raw colours outside the tokens, no inline styles except data values, no old fonts."""
    css = CSS.read_text(encoding="utf-8")
    tokens, rest = css.split("color-scheme:light;", 1)
    assert not re.findall(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(|hsl\(", rest)
    pages = _sources(["*.html", "*/*.html"])
    assert not re.findall(r'style="(?!--)[^"]*"', pages)
    assert not re.findall(r"--i:|class=\"[^\"]*\brise\b", pages)
    assert not re.findall(r"#[0-9A-Fa-f]{6}\b", pages.replace('content="#ffffff"', ""))
    for old in ["Space Grotesk", "Space+Grotesk", "Jakarta", "IBM Plex Mono", "JetBrains"]:
        assert old not in css + pages, old


if __name__ == "__main__" and "--write-baseline" in sys.argv:
    sys.path.insert(0, str(ROOT))
    BASELINE.write_text(json.dumps(build_baseline(), indent=1) + "\n", encoding="utf-8")
    print("written", BASELINE)
