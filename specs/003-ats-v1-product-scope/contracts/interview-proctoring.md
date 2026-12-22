# Contract: Candidate-Side Proctoring and Verification

Candidate routes are reachable only with the interview token, like the existing candidate routes. Nothing here returns a score, rating, claim or expected answer to the candidate.

## Consent and start

`GET /interview/{token}` (existing page) shows, when `proctoring_level != "off"` and monitoring was not waived, a second notice before the start button: what is monitored, what is stored, who sees it, how long it is kept, and what happens if they decline. Two separate boxes: interview notice (existing) and monitoring notice.

`POST /interview/{token}/begin` (existing) additionally requires `agree_monitoring` when monitoring applies. On success it stores `proctoring_consent_text` and `proctoring_consented_at` and audits `proctoring_consent`. Without it the interview does not start and the page shows contact instructions.

No monitoring script starts and no event is accepted before consent.

## Device check

Before the first question the room runs a camera and microphone check in the browser. Failure is posted as a technical `device_check_failed` event and the page shows how to fix it. If it cannot be fixed the candidate can contact the recruiter, who may waive monitoring. A failed check never counts as misconduct.

## Events

`POST /interview/{token}/proctor/events`

Request, JSON, batched (at most 20 per call):

```json
{
  "client_id": "tab-3f9c",
  "events": [
    {"kind": "window_left", "turn": 2, "duration_ms": 8400},
    {"kind": "paste", "turn": 2, "detail": {"chars": 420}},
    {"kind": "no_face", "turn": 3, "duration_ms": 6000}
  ]
}
```

Response: `204 No Content`. The server never reveals ratings or counts.

Rules:
- Accepted only when status is `awaiting_answer`, `evaluating`, `preparing` or `summarizing`, consent exists, `proctoring_level != "off"` and not waived. Otherwise `204` and the events are dropped.
- Unknown `kind` values are ignored. `weight` and `technical` are set by the server from its own table, never taken from the request.
- `detail` is size-limited and filtered to known keys. Pasted text, audio and video are never accepted.
- Per-interview cap on stored events (500). Over the cap, events are counted in one summary event.
- Rate limit: at most 60 events per minute per interview.
- Allowed kinds from the browser: `window_left`, `paste`, `no_face`, `multiple_faces`, `camera_lost`, `microphone_lost`, `monitoring_unavailable`, `device_check_failed`, `connection_lost`. `second_window` is created by the server only.

## Heartbeat

`POST /interview/{token}/proctor/heartbeat` with `{"client_id": "tab-3f9c"}` every 15 seconds. The server remembers the first `client_id` it saw as the active window. A different `client_id` while the first is still alive (seen in the last 45 seconds) creates a `second_window` event. Response is `204`.

## Snapshots

`POST /interview/{token}/proctor/snapshot`, multipart, one JPEG (max 150 KB), with `kind` (`no_face` or `multiple_faces`) and `turn`. Stored only when snapshots are enabled and the per-interview cap (default 10) is not reached. Response `204`. Stored under `proctoring/{session_id}/`.

## Candidate-visible reminders

The room page shows a short polite reminder in the page when the browser itself detects a rule break (for example "Please stay on this tab while you answer"). The reminder text is fixed and never mentions the rating or counts.

## Rating (server side, recruiter-only)

The browser raises `no_face` or `multiple_faces` only after the condition lasts 5 seconds (3 seconds in strict mode). Computed when the interview completes, and recomputed when events arrive late. Weights live in `interview/proctoring.py` and are shown on the report.

| Event kind | Weight |
|---|---|
| `window_left` | 1 (strict: 2) |
| `paste` | 2 |
| `no_face` | 1 |
| `multiple_faces` | 3 |
| `camera_lost`, `microphone_lost` | 1 |
| `second_window` | 3 |
| `connection_lost`, `monitoring_unavailable`, `device_check_failed` | 0 (technical, listed separately) |

Initial rating thresholds: 0 to 2 `clean`, 3 to 7 `some_concerns`, 8 or more `serious_concerns`. Waived monitoring gives `unmonitored`. If monitoring never worked gives `unavailable`. Thresholds are a leadership tuning point.

The rating is written to `integrity_rating` and `integrity_score` only. Engine grading code must not import or read them.

## Verification flow

1. At `prepare`, Python selects claims from the masked context and sets `verification_planned` and `verification_note`.
2. After the last skill turn, the engine creates verification turns (`kind="verification"`, `claim` set). The writer agent produces the question text from one masked claim.
3. The candidate answers like any other question. The room page shows the question only.
4. The assessor agent returns `{result, reason}`, stored on the turn. A failure stores `unavailable`, audits `verification_unavailable`, and the interview carries on.
5. The overall summary, tally, average and readiness band exclude verification turns.

Candidate pages must not render `claim`, `verification` or any reference answer.

## Retention

`python -m app.interview.proctoring purge` deletes events and snapshot files for interviews past `PROCTORING_RETENTION_DAYS` (default 30) after completion and writes one `proctoring_purged` audit row per interview. The recruiter dashboard load calls the same function. Deleting a candidate removes their interviews' events and snapshot folders.
