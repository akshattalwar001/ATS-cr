"""Builders for test resumes: plain text, PDF (reportlab) and DOCX (python-docx)."""
import random

VOCAB = ("alpha river stone cloud method garden signal bridge orange planet quiet engine forest anchor "
         "ribbon canvas thunder meadow lantern copper violet harbor pencil rocket silver tunnel yellow "
         "marble island velvet puzzle summit pepper whisper compass crystal feather mosaic horizon "
         "ladder beacon saddle thistle walnut kernel basket origin vessel ember quartz").split()


def filler(tag: str, n: int = 45) -> str:
    """Unique-per-tag padding so test resumes never look like duplicates of each other."""
    rng = random.Random(tag)
    return " ".join(rng.choice(VOCAB) for _ in range(n))


def resume_text(tag: str, roles: list[str], extra: list[str] | None = None) -> str:
    """`roles` are lines such as 'Senior Engineer, Acme  Jan 2020 - Present'."""
    lines = ["Summary", filler(tag), "", "Experience", *roles, "", *(extra or [])]
    return "\n".join(lines)


def make_pdf(path, visible: list[str], hidden: list[tuple[str, str]] = (), dark_box_white_text: str = ""):
    """Write a PDF. `hidden` is a list of (text, method): white, gray_white, cmyk_white, tiny, off_page."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    y = h - 60
    c.setFont("Helvetica", 11)
    for line in visible:
        c.setFillColorRGB(0, 0, 0)
        c.drawString(50, y, line[:110])
        y -= 16
    for text, method in hidden:
        if method == "white":
            c.setFillColorRGB(1, 1, 1)
            c.setFont("Helvetica", 11)
            c.drawString(50, y, text)
        elif method == "gray_white":
            c.setFillGray(1)
            c.setFont("Helvetica", 11)
            c.drawString(50, y, text)
        elif method == "cmyk_white":
            c.setFillColorCMYK(0, 0, 0, 0)
            c.setFont("Helvetica", 11)
            c.drawString(50, y, text)
        elif method == "tiny":
            c.setFillColorRGB(0, 0, 0)
            c.setFont("Helvetica", 1)
            c.drawString(50, y, text)
        elif method == "off_page":
            c.setFillColorRGB(0, 0, 0)
            c.setFont("Helvetica", 11)
            c.drawString(-900, y, text)
        y -= 16
    if dark_box_white_text:
        c.setFillColorRGB(0.1, 0.1, 0.3)
        c.rect(40, y - 8, 500, 22, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("Helvetica", 11)
        c.drawString(50, y, dark_box_white_text)
    c.setTitle("Resume")
    c.setAuthor("Test Author")
    c.save()
    return path


def make_docx(path, visible: list[str], hidden: list[tuple[str, str]] = ()):
    """Write a DOCX. `hidden` is a list of (text, method): white, tiny, hidden_flag."""
    import docx
    from docx.shared import Pt, RGBColor
    d = docx.Document()
    for line in visible:
        d.add_paragraph(line)
    for text, method in hidden:
        run = d.add_paragraph().add_run(text)
        if method == "white":
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        elif method == "tiny":
            run.font.size = Pt(1)
        elif method == "hidden_flag":
            run.font.hidden = True
    d.core_properties.author = "Test Author"
    d.save(str(path))
    return path
