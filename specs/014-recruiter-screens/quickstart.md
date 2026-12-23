# Quickstart: check spec 014

```powershell
pytest
uvicorn app.main:app --reload
```

Do not run `python seed.py` or "Reset to demo data" on a database you want to keep: both wipe it.

1. **Candidate with no findings**: open Timeline and Skill history. Roles and every job skill are listed.
2. **Candidate with findings**: the findings sit on their role or skill; "Mark checked" works.
3. **Overlapping roles**: a neutral note, no count on the tab.
4. **Overview**: score, decision, missing required skills and attention items visible without scrolling at 1366×768.
5. **Candidate list**: open the skills dropdown, pick two with "all", order by most experience; switch tabs; reload; "Clear filters".
6. **New job**: paste a posting, click "Fill the form": spinner at once, button disabled; Back leaves it usable
   (this makes one paid Claude call).
7. Narrow the window: the three screens stay usable.
