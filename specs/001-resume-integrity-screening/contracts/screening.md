# Contract: Screening Module Interface

The internal interface between `pipeline.process_application` and `app/screening/`. Tests call it
directly.

## Entry point

```python
run_screening(db, app: Application, text: str, masked: str) -> ScreeningResult
```

- It is called by `process_application` after scoring, inside its own `try`. If it raises, the
  pipeline sets `screening_status="error"`, audits `screening_error`, and keeps the scoring result.
- It replaces the application's findings as described in the data model's "Finding lifecycle", and
  applies the rejection rule from research R8.
- It sets `screened_at`, `screening_status`, `doc_meta`, `shingles` and `person_key`.
- It does not commit. The pipeline commits once.

```python
@dataclass
class ScreeningResult:
    findings: list[Finding]   # all kinds, including plausibility
    rejected: bool            # True if this run set status="rejected"
    status: str               # ok | partial | skipped | error
```

```python
@dataclass
class Finding:
    kind: str
    summary: str
    evidence: dict
    related_application_id: int | None = None
    factual: bool = True      # False only for kind="plausibility"
```

## Pure check functions

None of these touch the database or the network, except `plausibility_notes`, which calls the
network.

| Function | Input | Output |
|---|---|---|
| `timeline.find_issues(text: str, today: date)` | visible resume text | `list[Finding]` (overlap, regression, jump) |
| `skill_history.find_issues(text: str, today: date)` | visible resume text | `list[Finding]` |
| `document.inspect(path: str)` | resume file path | `DocReport(visible_text: str, hidden: list[Finding], meta: dict)`. For `.txt`/`.md`: empty `hidden` and `meta`, `visible_text` = file text |
| `document.visible_text(path: str)` | resume file path | `str`. Used by `parser.extract_text` for PDF and DOCX (FR-005) |
| `duplicates.shingle_hashes(masked: str)` | masked text | `list[int]` (≤ 2,000) |
| `duplicates.find(db, app, hashes)` | | `list[Finding]` for this app, plus mirror findings added to the matched applications |
| `duplicates.shared_contacts(db, app)` | | `list[Finding]`, mirrored on the other application |
| `plausibility.plausibility_notes(masked: str, job_title: str)` | masked text only | `list[Finding]` with `factual=False`; `[]` with no key; raises `PlausibilityUnavailable` when the service fails |
| `notice.build_rejection_notice(app)` | | `(subject, body)`, with no findings, scores or resume text |

## Guarantees the tests check

1. `plausibility_notes` receives only text equal to `mask_identity()` output (Principle I).
2. With `plausibility_notes` raising, `run_screening` still returns the factual findings and
   `status="partial"`.
3. Hidden-only skills do not change `rule_score` (SC-003).
4. One person (same `person_key`) applying to two jobs produces no `duplicate` or
   `shared_contact` finding.
5. `run_screening` never changes `status` when `decided_by_human` or `screening_locked` is set, or
   when word count < `MIN_WORDS`.
