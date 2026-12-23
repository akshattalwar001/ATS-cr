# Data Model

## Job
| Field | Type | Rule |
|---|---|---|
| `auto_reject` | boolean, default false | Allows screening to reject applications to this job. Missing counts as false. |

## ScreeningFinding (no stored change)
`serious` is derived:

| Kind | Evidence | Serious |
|---|---|---|
| `hidden_text`, `duplicate` | any | yes |
| `shared_contact` | `field = email` | yes |
| `shared_contact` | `field = phone` | no |
| `skill_history` | `type = tool_age` | yes |
| `skill_history` | `type = total_years` | no |
| `timeline`, `plausibility`, anything else | any | no |

## Application: screening rejection states

| From | Event | To |
|---|---|---|
| undecided | processed, serious finding, job allows, not locked | rejected, waiting |
| undecided | processed, serious finding, job does not allow | undecided |
| rejected, waiting | re-scored with no serious finding, or job no longer allows | undecided |
| rejected, waiting | one-time correction, no serious finding stored | undecided |
| rejected, waiting | setting turned off, or a mirror finding arrives | unchanged |
| rejected, confirmed / decided by a person | anything automatic | unchanged |
