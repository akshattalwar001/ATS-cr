from datetime import datetime, timezone
from sqlalchemy import String, Text, Integer, Float, Boolean, DateTime, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base


def now():
    return datetime.now(timezone.utc)


class Recruiter(Base):
    __tablename__ = "recruiters"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    required_skills: Mapped[list] = mapped_column(JSON, default=list)
    nice_skills: Mapped[list] = mapped_column(JSON, default=list)
    min_years: Mapped[float] = mapped_column(Float, default=0)
    education_level: Mapped[str] = mapped_column(String(50), default="")  # "", bachelor, master, phd
    knockouts: Mapped[list] = mapped_column(JSON, default=list)  # keywords that must appear, e.g. "work permit"
    shortlist_threshold: Mapped[float] = mapped_column(Float, default=70)
    reject_threshold: Mapped[float] = mapped_column(Float, default=35)
    use_llm: Mapped[bool] = mapped_column(Boolean, default=False)
    # One AI-interview difficulty per job, so every candidate for the role is held to the same bar.
    interview_difficulty: Mapped[str] = mapped_column(String(10), default="medium")  # easy, medium, hard
    # Automatic shortlisting (app/shortlisting.py): on by default, switch off per job.
    auto_shortlist: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    applications: Mapped[list["Application"]] = relationship(back_populates="job", cascade="all, delete-orphan")


class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(50), default="")
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    applications: Mapped[list["Application"]] = relationship(back_populates="candidate", cascade="all, delete-orphan")


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id"))
    resume_path: Mapped[str] = mapped_column(String(500))
    resume_text: Mapped[str] = mapped_column(Text, default="")
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    explanation: Mapped[str] = mapped_column(Text, default="")
    knocked_out: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_review: Mapped[str] = mapped_column(Text, default="")  # final narrative review (Groq)
    source_message_id: Mapped[str] = mapped_column(String(255), default="")  # Graph message id if ingested from email
    # auto_status is the machine suggestion; status is the human-confirmed state
    auto_status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, shortlist, review, reject
    status: Mapped[str] = mapped_column(String(20), default="new")  # new, shortlisted, hold, rejected
    decided_by_human: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    job: Mapped[Job] = relationship(back_populates="applications")
    candidate: Mapped[Candidate] = relationship(back_populates="applications")
    interviews: Mapped[list["InterviewSession"]] = relationship(back_populates="application", cascade="all, delete-orphan")
    # Automatic shortlisting (app/shortlisting.py).
    shortlist_state: Mapped[str] = mapped_column(String(12), default="")  # "", auto, confirmed, overturned, withdrawn
    auto_shortlisted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    shortlist_reviewed_by: Mapped[str] = mapped_column(String(255), default="")
    shortlist_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    shortlist_locked: Mapped[bool] = mapped_column(Boolean, default=False)  # a recruiter overturned: never auto-shortlist again
    # Resume integrity screening (app/screening). decision_source says who set `status`.
    decision_source: Mapped[str] = mapped_column(String(20), default="")  # "", recruiter, screening, shortlist
    rejection_state: Mapped[str] = mapped_column(String(30), default="")  # "", awaiting_confirmation, confirmed, overturned
    auto_rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reviewed_by: Mapped[str] = mapped_column(String(255), default="")
    rejection_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    screening_locked: Mapped[bool] = mapped_column(Boolean, default=False)  # a recruiter overturned: never auto-reject again
    notice_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notice_mode: Mapped[str] = mapped_column(String(10), default="")  # sent, dry_run, failed
    screened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    screening_status: Mapped[str] = mapped_column(String(20), default="")  # ok, partial, skipped, error
    doc_meta: Mapped[dict] = mapped_column(JSON, default=dict)
    shingles: Mapped[list] = mapped_column(JSON, default=list)
    person_key: Mapped[str] = mapped_column(String(255), default="", index=True)
    findings: Mapped[list["ScreeningFinding"]] = relationship(
        back_populates="application", cascade="all, delete-orphan",
        foreign_keys="ScreeningFinding.application_id")


class ScreeningFinding(Base):
    """One neutral item a recruiter should verify about an application."""
    __tablename__ = "screening_findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), index=True)
    # timeline, skill_history, hidden_text, duplicate, shared_contact, plausibility
    kind: Mapped[str] = mapped_column(String(20))
    factual: Mapped[bool] = mapped_column(Boolean, default=True)  # False only for plausibility
    summary: Mapped[str] = mapped_column(String(300))
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    fingerprint: Mapped[str] = mapped_column(String(64), default="")
    related_application_id: Mapped[int | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"), nullable=True)
    state: Mapped[str] = mapped_column(String(10), default="open")  # open, checked
    note: Mapped[str] = mapped_column(Text, default="")
    checked_by: Mapped[str] = mapped_column(String(255), default="")
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    application: Mapped[Application] = relationship(back_populates="findings", foreign_keys=[application_id])
    related_application: Mapped[Application | None] = relationship(foreign_keys=[related_application_id])


class InterviewSession(Base):
    """One AI interview. The token in the candidate's link is the only way in for now."""
    __tablename__ = "interview_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"), nullable=True)
    # The ATS job whose posting defines the questions. Every interview has one.
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id"), nullable=True)
    company: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200))
    difficulty: Mapped[str] = mapped_column(String(10), default="medium")  # easy, medium, hard
    max_questions: Mapped[int] = mapped_column(Integer, default=5)
    # ready, preparing, awaiting_answer, evaluating, summarizing, completed, error
    status: Mapped[str] = mapped_column(String(20), default="ready")
    error_step: Mapped[str] = mapped_column(String(20), default="")  # step to re-run on retry
    error_message: Mapped[str] = mapped_column(Text, default="")
    research_notes: Mapped[str] = mapped_column(Text, default="")
    overall: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_by: Mapped[str] = mapped_column(String(255), default="")
    # Resume evidence the questions may draw on (masked, job-relevant snippets only).
    candidate_context: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    personalised: Mapped[bool] = mapped_column(Boolean, default=False)
    # The exact notice the candidate agreed to before starting, and when they agreed.
    consent_notice: Mapped[str] = mapped_column(Text, default="")
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Invitation email: when it went out (or was written to the outbox), to whom, and how.
    invited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    invited_to: Mapped[str] = mapped_column(String(255), default="")
    invite_mode: Mapped[str] = mapped_column(String(10), default="")  # "sent" or "dry_run"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    application: Mapped[Application | None] = relationship(back_populates="interviews")
    job: Mapped[Job | None] = relationship()
    turns: Mapped[list["InterviewTurn"]] = relationship(back_populates="session", cascade="all, delete-orphan",
                                                        order_by="InterviewTurn.number")


class InterviewTurn(Base):
    __tablename__ = "interview_turns"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("interview_sessions.id"))
    number: Mapped[int] = mapped_column(Integer)
    competency: Mapped[str] = mapped_column(String(200), default="")  # what this question tests
    question: Mapped[str] = mapped_column(Text)
    reference_answer: Mapped[str] = mapped_column(Text, default="")
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Follow-up question generated while the candidate is still answering this one.
    next_question: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    session: Mapped[InterviewSession] = relationship(back_populates="turns")


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    actor: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(100))
    application_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")
