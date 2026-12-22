# Quickstart: Upload Resumes for a Job

## Automated (offline)

```powershell
pytest tests/test_bulk_upload.py
pytest
```

Expected: all pass with no keys set.

## Manual

1. `python seed.py` (demo data), then `uvicorn app.main:app --reload`; log in as recruiter@example.com.
2. Make a folder `C:\tmp\fair` with:
   - `ana.txt` holding "Ana Silva", "ana@example.com" and a few skill lines matching a demo job;
   - `sub\ben.txt` with another email;
   - `noemail.txt` with text but no email;
   - `photo.png`; a copy of `ana.txt` as `sub\ana-copy.txt`;
   - `cara.jpg`: a screenshot of a short resume showing "cara@example.com".
3. Dashboard → **Upload resumes** → pick a job, pick the folder, tick the confirmation, **Start upload**.
4. Expect the run page with 6 rows: 3 New candidate (including the JPEG), 1 Duplicate, 1 No email address, 1 Unsupported file type, and summary "<Job>, 6 files: 3 new, 1 duplicate, 1 no email address, 1 unsupported file type."
5. Open a new candidate: it shows "Uploaded by recruiter: recruiter@example.com" and the usual score, screening and shortlisting.
6. Upload the same folder again: no new applications (SC-005).
7. Open the job's recruiter page → **Upload resumes**: the job is already chosen.
8. `/recruiter/audit` shows `run_started`, `ingested` ×2 and `upload_finished`, with no file names.
9. Submit with no confirmation ticked: the panel reopens with "Confirm you have the right to process these resumes." and nothing is stored.

See [contracts/upload.md](contracts/upload.md) and [data-model.md](data-model.md).
