"""Resume file inspection: hidden text and basic file details.

Hidden text is text a human reader cannot see but a keyword matcher can: white or near-white
colour, fonts under 2 pt, or text placed off the page. It is removed from the text that gets
scored, and listed as a finding when it makes up at least MIN_HIDDEN_WORDS words.

Known limit: white text over a dark filled box is treated as visible, but white text over a
background image is not recognised either way.
"""
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .base import Finding

MIN_HIDDEN_WORDS = 3
TINY_PT = 2.0
WHITE_MIN = 0.95


@dataclass
class DocReport:
    visible_text: str
    hidden: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)


def _near_white(color) -> bool:
    if color is None:
        return False
    if isinstance(color, (int, float)):
        return float(color) >= WHITE_MIN
    try:
        vals = [float(c) for c in color]
    except (TypeError, ValueError):
        return False
    if len(vals) == 1:
        return vals[0] >= WHITE_MIN
    if len(vals) == 3:
        return all(v >= WHITE_MIN for v in vals)
    if len(vals) == 4:
        return all(v <= 1 - WHITE_MIN for v in vals)
    return False


def _hidden_finding(method_counts: Counter, hidden_text: str) -> Finding | None:
    words = hidden_text.split()
    if len(words) < MIN_HIDDEN_WORDS:
        return None
    method = method_counts.most_common(1)[0][0]
    how = {"white": "white or near-white colour", "tiny": "a font under 2 pt",
           "off_page": "a position outside the page", "hidden_flag": "the document's hidden-text setting"}[method]
    sample = " ".join(words)[:200]
    return Finding(kind="hidden_text",
                   summary=f"The file contains {len(words)} words a reader cannot see ({how})",
                   evidence={"method": method, "words": len(words), "sample": sample})


def _inspect_pdf(path: str) -> DocReport:
    import pdfplumber
    visible_parts, hidden_parts, methods = [], [], Counter()
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            backgrounds = [r for r in page.rects
                           if r.get("fill") and not _near_white(r.get("non_stroking_color"))]

            def classify(ch):
                if ch.get("size") is not None and float(ch["size"]) < TINY_PT:
                    return "tiny"
                if (ch["x0"] > page.width + 1 or ch["x1"] < -1 or ch["top"] > page.height + 1
                        or ch["bottom"] < -1):
                    return "off_page"
                if _near_white(ch.get("non_stroking_color")):
                    cx, cy = (ch["x0"] + ch["x1"]) / 2, (ch["top"] + ch["bottom"]) / 2
                    if any(r["x0"] <= cx <= r["x1"] and r["top"] <= cy <= r["bottom"] for r in backgrounds):
                        return None  # white text on a dark box is a design choice
                    return "white"
                return None

            kinds = {id(c): classify(c) for c in page.chars}
            for k in kinds.values():
                if k:
                    methods[k] += 1
            visible = page.filter(lambda o: o.get("object_type") != "char" or kinds.get(id(o)) is None)
            hidden = page.filter(lambda o: o.get("object_type") == "char" and kinds.get(id(o)) is not None)
            visible_parts.append(visible.extract_text() or "")
            hidden_parts.append(hidden.extract_text() or "")
        md = pdf.metadata or {}
    meta = {"producer": str(md.get("Producer", "") or ""), "creator": str(md.get("Creator", "") or ""),
            "author": str(md.get("Author", "") or ""), "created": str(md.get("CreationDate", "") or "")}
    hidden_text = "\n".join(h for h in hidden_parts if h)
    f = _hidden_finding(methods, hidden_text)
    return DocReport("\n".join(visible_parts), [f] if f else [], meta)


def _run_hidden(run) -> str | None:
    from docx.shared import Pt
    font = run.font
    if font.hidden:
        return "hidden_flag"
    if font.size is not None and font.size < Pt(TINY_PT):
        return "tiny"
    try:
        rgb = font.color.rgb if font.color is not None and font.color.type is not None else None
    except Exception:
        rgb = None
    if rgb is not None and all(c >= 0xF2 for c in (rgb[0], rgb[1], rgb[2])):
        return "white"
    return None


def _inspect_docx(path: str) -> DocReport:
    import docx
    d = docx.Document(path)
    visible_lines, hidden_parts, methods = [], [], Counter()
    for p in d.paragraphs:
        flagged = [(r, _run_hidden(r)) for r in p.runs]
        if not any(k for _, k in flagged):
            visible_lines.append(p.text)
            continue
        visible_lines.append("".join(r.text for r, k in flagged if not k))
        for r, k in flagged:
            if k:
                methods[k] += 1
                hidden_parts.append(r.text)
    cp = d.core_properties
    meta = {"producer": "", "creator": cp.last_modified_by or "", "author": cp.author or "",
            "created": cp.created.isoformat() if cp.created else ""}
    f = _hidden_finding(methods, " ".join(hidden_parts)) if hidden_parts else None
    return DocReport("\n".join(visible_lines), [f] if f else [], meta)


def inspect(path: str) -> DocReport:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return _inspect_pdf(path)
    if ext == ".docx":
        return _inspect_docx(path)
    if ext in (".txt", ".md"):
        return DocReport(Path(path).read_text(errors="ignore"))
    if ext in (".jpg", ".jpeg"):  # an image has no hidden layer: OCR text, no findings (specs/010)
        from .. import ocr
        return DocReport(ocr.image_text(path))
    raise ValueError(f"Unsupported resume type: {ext}")


def visible_text(path: str) -> str:
    return inspect(path).visible_text
