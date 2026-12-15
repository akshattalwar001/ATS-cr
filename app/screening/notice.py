"""The email a candidate gets once a recruiter confirms an automated rejection.

It says automated screening was involved and how to ask for a further review. It never
includes findings, scores or resume text.
"""


def build_rejection_notice(app) -> tuple[str, str]:
    cand, job = app.candidate, app.job
    first = (cand.name or "").split()[0] if (cand.name or "").strip() else "there"
    subject = f"Your application for {job.title}"
    body = (
        f"Hi {first},\n\n"
        f"Thank you for applying for {job.title}. After review, we will not be taking your "
        f"application further.\n\n"
        f"This decision was made with the help of automated screening, and a member of our "
        f"hiring team has reviewed it. If you believe it was a mistake, or you would like a "
        f"person to look at your application again, reply to this email and we will arrange a "
        f"further review.\n\n"
        f"We appreciate your interest.\n\n"
        f"{job.title} hiring team\n"
    )
    return subject, body
