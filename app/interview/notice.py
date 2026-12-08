"""The notice a candidate must agree to before an AI interview starts.

DRAFT wording: a person responsible for data protection should review it before candidates see it.
The exact text shown is stored on the interview (consent_notice), so changing it here never
rewrites what an earlier candidate agreed to.
"""

_RESUME = (
    "Your resume is used to help write some of the questions, so they can ask about projects you "
    "described. Your name, email address and phone number are removed first, and sections such as "
    "hobbies, volunteering and languages are left out."
)
_ANSWERS = (
    "Your answers are scored by an AI interviewer and read by the hiring team, who make every "
    "decision. Only the hiring team can see your answers and the interview report."
)


def notice_text(personalised: bool) -> str:
    return f"{_RESUME} {_ANSWERS}" if personalised else _ANSWERS
