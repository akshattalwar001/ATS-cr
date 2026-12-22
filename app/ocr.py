"""Local text recognition (OCR) for JPEG resumes uploaded by a recruiter (specs/010).

The only module that imports the OCR engine. It runs on this server with bundled models: the image never
leaves the machine (constitution Principle I). The engine is loaded lazily on the first image, so nothing
else pays for it, and tests stub ``image_text``.
"""
from pathlib import Path

IMAGE_EXT = {".jpg", ".jpeg"}

_engine = None


class OcrError(Exception):
    """OCR is not installed here, or it could not read this image."""


def _get_engine():
    global _engine
    if _engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except Exception as e:  # not installed or broken install
            raise OcrError(f"OCR engine unavailable: {e}") from e
        _engine = RapidOCR()
    return _engine


_cache: dict[tuple[str, float, int], str] = {}  # (path, mtime, size) -> text; one image is read once per process
_CACHE_MAX = 256


def image_text(path: str | Path) -> str:
    """Text in the image, one recognised line per line, top to bottom. Raises OcrError on any failure.

    Intake, scoring and screening each ask for the text of the same file; the cache makes that one OCR pass.
    """
    p = Path(path)
    try:
        st = p.stat()
        key = (str(p.resolve()), st.st_mtime, st.st_size)
    except OSError as e:
        raise OcrError(f"Could not read the image: {e}") from e
    if key in _cache:
        return _cache[key]
    text = _recognise(p)
    if len(_cache) >= _CACHE_MAX:
        _cache.pop(next(iter(_cache)))
    _cache[key] = text
    return text


def _recognise(path: Path) -> str:
    engine = _get_engine()
    try:
        result, _ = engine(str(path))
    except Exception as e:
        raise OcrError(f"Could not read the image: {e}") from e
    if not result:
        return ""
    # result rows: [box (4 points), text, score]; sort by top edge, then left edge.
    rows = sorted(result, key=lambda r: (round(min(p[1] for p in r[0]) / 10), min(p[0] for p in r[0])))
    return "\n".join(str(r[1]) for r in rows if r[1])
