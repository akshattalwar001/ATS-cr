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
    session_version: Mapped[int] = mapped_column(Integer, default=0)  # raising it signs the recruiter out everywhere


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
    # Automatic shortlisting (app/shortlisting.py): off by default, and locked until a fairness pass (fairness_gate.py).
    auto_shortlist: Mapped[bool] = mapped_column(Boolean, default=False)
    # Allows integrity screening to reject applications to this job (specs/016). Off unless a recruiter turns it on.
    auto_reject: Mapped[bool] = mapped_column(Boolean, default=False)
    # AI interview extras (specs/003-ats-v1-product-scope). Copied onto each interview when it is created.
    proctoring_level: Mapped[str] = mapped_column(String(10), default="standard")  # off, standard, strict
    verification_questions: Mapped[int] = mapped_column(Integer, default=2)
    # specs/012 FR-021a: thresholds were set for the old score weights; shown until the job is next saved.
    threshold_review_due: Mapped[bool] = mapped_column(Boolean, default=False)
    whole_skills: Mapped[list] = mapped_column(JSON, default=list)  # families counted with all parts (specs/013)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    applications: Mapped[list["Application"]] = relationship(back_populates="job", cascade="all, delete-orphan",
                                                             order_by="Application.id")


class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(50), default="")
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    # careers_form, email_implied or recruiter_upload; "" for candidates created before specs/010
    consent_basis: Mapped[str] = mapped_column(String(20), default="")
    # specs/012 FR-024a: optional consent to be considered for other roles (careers form only); withdrawable.
    consider_other_roles: Mapped[bool] = mapped_column(Boolean, default=False)
    consider_other_roles_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    applications: Mapped[list["Application"]] = relationship(back_populates="candidate", cascade="all, delete-orphan",
                                                             order_by="Application.id")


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
    ai_review: Mapped[str] = mapped_column(Text, default="")  # final narrative review (Claude)
    source_message_id: Mapped[str] = mapped_column(String(255), default="")  # Graph message id if ingested from email
    job_match: Mapped[str] = mapped_column(String(8), default="")  # email intake: "exact" or "close" (specs/009)
    match_subject: Mapped[str] = mapped_column(String(255), default="")  # email subject the job was matched from
    uploaded_by: Mapped[str] = mapped_column(String(255), default="")  # recruiter login if uploaded by a recruiter (specs/010)
    # "" never run by the processing graph, "running" a run started and has not finished, "done" (specs/011)
    processing_state: Mapped[str] = mapped_column(String(16), default="")
    # specs/012: stored skill matches with verified quotes, roles, outcomes, signals; None = scored before 012
    match_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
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
        foreign_keys="ScreeningFinding.application_id", order_by="ScreeningFinding.id")
    # Per-check screening result: {check: {status, flagged, reason, ran_at}}. See screening.base.CHECKS.
    screening_checks: Mapped[dict] = mapped_column(JSON, default=dict)
    # Live processing state, display only: {stage: {state, count, reason, at}}. See app/progress.py.
    pipeline: Mapped[dict] = mapped_column(JSON, default=dict)
    processing_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Latest processing trace (specs/007), for recruiter-feedback annotations in Phoenix. Empty when tracing is off.
    trace_id: Mapped[str] = mapped_column(String(32), default="")
    trace_span_id: Mapped[str] = mapped_column(String(16), default="")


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

    @property
    def serious(self) -> bool:
        """May reject on its own when the job allows it; anything else is a note to check (specs/016)."""
        from .screening.base import is_serious
        return is_serious(self.kind, self.evidence)


class ProcessingRun(Base):
    """One mailbox fetch. The run page polls this to show real progress."""
    __tablename__ = "processing_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), default="mailbox")
    status: Mapped[str] = mapped_column(String(12), default="running")  # running, done, failed ("stalled" is computed)
    started_by: Mapped[str] = mapped_column(String(255), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieve: Mapped[dict] = mapped_column(JSON, default=dict)  # {state, found, downloaded, error}
    items: Mapped[list] = mapped_column(JSON, default=list)  # one entry per message
    tally: Mapped[dict] = mapped_column(JSON, default=dict)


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
    # Proctoring and verification (specs/003-ats-v1-product-scope). Empty level = interview from before V1.
    proctoring_level: Mapped[str] = mapped_column(String(10), default="")  # "", off, standard, strict
    verification_planned: Mapped[int] = mapped_column(Integer, default=0)
    verification_note: Mapped[str] = mapped_column(String(200), default="")
    proctoring_consent_text: Mapped[str] = mapped_column(Text, default="")
    proctoring_consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    proctoring_waived_by: Mapped[str] = mapped_column(String(255), default="")
    proctoring_waiver_reason: Mapped[str] = mapped_column(String(300), default="")
    integrity_rating: Mapped[str] = mapped_column(String(20), default="")
    integrity_score: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    application: Mapped[Application | None] = relationship(back_populates="interviews")
    job: Mapped[Job | None] = relationship()
    turns: Mapped[list["InterviewTurn"]] = relationship(back_populates="session", cascade="all, delete-orphan",
                                                        order_by="InterviewTurn.number")
    proctor_events: Mapped[list["ProctorEvent"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="ProctorEvent.id")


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
    # skill (default) or verification. A verification turn tests one masked resume claim; recruiter-only data.
    kind: Mapped[str] = mapped_column(String(15), default="skill")
    claim: Mapped[str] = mapped_column(Text, default="")
    verification: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # {result, reason}
    session: Mapped[InterviewSession] = relationship(back_populates="turns")


class ProctorEvent(Base):
    """One monitored occurrence during an interview. Advisory only: never read by grading."""
    __tablename__ = "proctor_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("interview_sessions.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    kind: Mapped[str] = mapped_column(String(24))
    turn_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    technical: Mapped[bool] = mapped_column(Boolean, default=False)
    weight: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    snapshot_path: Mapped[str] = mapped_column(String(500), default="")
    session: Mapped[InterviewSession] = relationship(back_populates="proctor_events")


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    actor: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(100))
    application_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")


class AICall(Base):
    """One AI call made by the product (specs/005). Holds no prompt, response or resume text.

    Operational telemetry for the recruiter quality view; pruned after 180 days, unlike AuditLog.
    """
    __tablename__ = "ai_call"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    step: Mapped[str] = mapped_column(String(40))  # see app.ai_calls.STEPS
    outcome: Mapped[str] = mapped_column(String(20))  # see app.ai_calls.OUTCOMES
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    application_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # no FK: deleting an application never fails on telemetry


class CompositeSkill(Base):
    """One skill in the shared library (specs/012): canonical key, alternative names, component skills."""
    __tablename__ = "composite_skills"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    alt_names: Mapped[list] = mapped_column(JSON, default=list)
    components: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String(10), default="seed")    # seed, job, recruiter
    esco_uri: Mapped[str] = mapped_column(String(200), default="")
    reviewed: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
