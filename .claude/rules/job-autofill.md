---
paths:
  - "app/job_autofill.py"
  - "app/templates/job_form.html"
---

# Job form autofill (`app/job_autofill.py`, specs/008)

- Thin module around one Claude call (`claude_client.structured`, fast tier, `record_content=False` so the pasted text is never traced). `extract_job_fields()` never raises; `clean_fields()` and `merge()` are pure and unit-tested.
- The route re-renders `job_form.html` from a values dict `v` (`_job_form_values()` in `main.py`, also used by New and Edit). AI-filled fields show an "AI" chip. Fewer than 30 words makes no AI call; text over 20,000 characters is cut.
- Audited as `job_autofill` (outcome and filled field names, never the text); AI step `job_autofill` on the Quality page.
