# Data Model: Professional UI Redesign

No stored data changes: no new table, column, setting or audit action.

The only shared vocabulary is how existing states are shown. Every page uses these words and tones, through the status macro in `_ui.html`.

| State (existing field) | Words shown | Tone |
|---|---|---|
| `status` new | Undecided | neutral |
| `status` shortlisted | Shortlisted | success |
| `status` hold | On hold | warning |
| `status` rejected | Rejected | danger |
| `auto_status` shortlist | Shortlist | success, outlined |
| `auto_status` review | Review | warning, outlined |
| `auto_status` reject | Reject | danger, outlined |
| `auto_status` pending | Pending | neutral, outlined |
| Check passed | existing `status_label` | success |
| Check flagged | existing `status_label` | warning |
| Check failed | existing `status_label` | danger |
| Check not run, pending, not recorded | existing `status_label` | neutral |
| Job open / closed | Open / Closed | success / neutral |

Suggestions are outlined and decisions are filled, so a machine suggestion never looks like a decision. The brand orange is never a status tone.
