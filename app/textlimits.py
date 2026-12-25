"""How long stored text may be, and cleaning text the database cannot hold.

PostgreSQL refuses text longer than its column and any null character; SQLite accepts both, so the app checks itself.
tests/test_input_limits.py keeps these limits equal to the column lengths in app/models.py.
"""
NAME = 200
EMAIL = 255
PHONE = 50
JOB_TITLE = 200
JOB_LOCATION = 200
COMPANY = 200
ROLE = 200
SKILL_NAME = 120
SUBJECT = 255
MESSAGE_ID = 255


def clean(text: str) -> str:
    """Without null characters."""
    return (text or "").replace("\x00", "")


def shorten(text: str, limit: int) -> str:
    """For text read from a resume or an email, where there is nobody to ask. Never for an email address."""
    return clean(text)[:limit]


def too_long(fields: dict) -> dict:
    """{field: message} for each (value, limit) over its limit. For typed form fields, which are never cut."""
    return {name: f"Too long: {len(value)} characters. The limit is {limit}."
            for name, (value, limit) in fields.items() if len(value) > limit}


def longest(values: list) -> str:
    """The longest entry of a list field, so one message covers the field."""
    return max(values, key=len, default="")
