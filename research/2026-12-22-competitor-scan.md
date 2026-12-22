# Competitor scan: enterprise AI hiring tools

**Date:** 22 Dec 2026. **Method:** web research by an AI research agent.

How the claims were sourced:
- **[read]**: the vendor's own page was opened.
- **[vendor, via search]**: a vendor page seen only in a search summary.
- **[unverified]**: press or secondary sources.

Check before quoting externally.

## 1. Products

| Product | Who it sells to | AI features | Trust and compliance claims |
|---|---|---|---|
| **Greenhouse** | Mid-market and enterprise | Talent Matching: tiers applicants against recruiter-set, weighted criteria. AI Interviewer. Scorecard summaries. Resume anonymisation. Real Talent fraud detection with CLEAR ID checks. | "Cannot automatically advance or reject candidates". Shows which criteria matched. Warden AI audit covering 10 protected classes, with a public dashboard and an audit before every release [read: greenhouse.com/bias-audit-statement]. ISO 42001. Says it is outside NYC LL144 scope [vendor, via search]. |
| **Ashby** | Fast-growing companies up to enterprise | Application review against criteria, AI interviewer, scheduling, notetaker, sourcing | No ranking or numeric ratings; a person decides. Outputs carry citations and can be overridden. In-app warnings on criteria that could cause bias. FairNow LL144 audit. Personal details removed before AI. No training on customer data. Candidates can opt out. SOC 2. Says it is "beginning to meet" EU AI Act objectives [read: ashbyhq.com/ai]. |
| **Eightfold** | Large enterprise and government | Talent matching, AI interviewer, fraud detection | BABL AI audit (Mar 2026) of more than 29M assessments, impact ratios published, lowest 0.88. SOC 2 Type II, ISO 42001, FedRAMP Moderate [read: eightfold.ai/trust/bias-audit-results]. Calls hiring AI "high-risk" under the EU AI Act [vendor, via search]. |
| **Workday (HiredScore, Paradox)** | Large enterprise | Candidate grading (Spotlight); conversational hiring for frontline roles (Paradox, about a $1B deal in 2025) | ISO 42001 (Schellman). NIST AI RMF review (Coalfire). A person makes the final decision. AI fact sheet per feature. Risk tiers per use case [read: workday.com responsible-ai-practices]. Spotlight audit summary published [vendor, via search]. |
| **HireVue** | Enterprise, high volume | AI interviewer, assessments, video interviews, scheduling, cheating and fraud checks | First published AI explainability statement, reviewed by the UK ICO. Candidates can opt out of AI evaluation [read: hirevue.com/blog/hiring/hirevue-ai-explainability-and-ethics]. Audits by DCI Consulting [vendor, via search]. The Center for Democracy & Technology criticised the statement as thin [unverified]. |
| **iCIMS** | Enterprise | Candidate ranking, AI search | TrustArc Responsible AI certification. BABL AI audits every year since 2022, with no adverse impact reported. Audit published in a Trust Portal [vendor, via search]. |
| **SmartRecruiters** | Enterprise | SmartAssistant matching | Annual LL144 audit by ConductorAI (2023); no newer one found [vendor, via search]. |
| **Beamery** | Enterprise talent CRM | TalentGPT, skills matching | Explainability statement. Live Warden AI dashboard. ISO 42001. "No automated decision-making" [vendor, via search]. |
| **Lever (Employ)** | Mid-market | AI interview companion, fraud signals | IBM watsonx.governance for "audit readiness" [vendor, via search]. |
| **Fountain** | Frontline roles, high volume | Voice AI recruiter ("Anna"); Copilot built on Claude | AI recommends, people decide. Audit trails. SOC 2 [vendor, via search]. |
| **Metaview, BrightHire (now part of Zoom)** | Interview notes on top of an existing ATS | Recording, notes, scorecards | SOC 2 Type II. Captures candidate consent. Handles deletion requests [vendor, via search]. |
| **AI-interviewer start-ups** (Alex, formerly Apriora; Ribbon; micro1; Mercor) | Volume hiring | Live voice interviews | Little published on trust. Some public failures, e.g. an Alex interview glitch [unverified]. |

**Cautionary case:** in July 2025, Paradox's McHire platform for McDonald's was found to have an admin test account with the password "123456". Paradox says five applicants' chats were accessed; researchers cited up to 64M application records (KrebsOnSecurity, Jul 2025). Buyers now ask about basic security hygiene, not just the AI.

## 2. What enterprise buyers expect, and where we stand

| Expectation (advertised by most vendors) | Our status |
|---|---|
| A person makes the final decision; AI only recommends | **Partly.** Recruiters can confirm or overturn, but our automatic reject and shortlist are real decisions. Greenhouse and Ashby advertise the opposite. Likely makes us an "automated employment decision tool" under NYC LL144. |
| Explainable output (matched criteria, citations) | **Have:** rule-based score breakdown. |
| Personal details removed before AI; no training on customer data | **Have** the masking. **Need** a written statement on how the AI providers use data. |
| Independent bias audit (LL144), ideally ongoing and public | **Lack.** Our four-fifths fairness checks are internal only. |
| ISO 42001 / SOC 2 Type II / FedRAMP | **Lack.** |
| Public explainability statement, AI fact sheets | **Lack.** The content already exists in our specs. |
| Candidate notice, opt-out or human alternative | **Partly.** There is an interview notice, but no opt-out of AI screening. |
| Fraud and identity checks | **Partly.** Our integrity screening covers resume content only; there is no identity check. |
| Audit trail | **Have.** |
| ATS and HR system integrations, SSO, scheduling, data residency | **Lack.** SSO and data residency were not checked in the code. |

## 3. Ideas worth borrowing, ranked by value for enterprise sales

1. **Public bias dashboard run by an independent auditor** (Greenhouse, Beamery, Eightfold via Warden AI, BABL AI, FairNow). We already compute the numbers, so a third-party audit is mostly paperwork.
2. **Per-customer settings for automatic decisions**, with **auto-reject off by default** and auto-shortlist optional, and a clear "no auto-reject" message (Greenhouse, Ashby). This removes the strongest buyer objection.
3. **AI explainability statement and per-feature fact sheets** (HireVue, Beamery, Workday). Cheap to produce from our specs.
4. **A roadmap to SOC 2 Type II first, then ISO 42001** (Eightfold, Workday, Beamery, Greenhouse).
5. **Bias warnings while a recruiter sets up a job** (Ashby). Flag knockout skills or degree requirements that could act as proxies for protected characteristics.
6. **Candidate opt-out and a way to ask for human review** (HireVue, Ashby, Workday). These fit the EU AI Act.
7. **Identity check before the AI interview** (Greenhouse Real Talent with CLEAR; Lever and Eightfold fraud signals). Pairs with our integrity screening.
8. **Trust portal:** one page with the audits, how data flows, and the subprocessors used (iCIMS).

## 4. What we can claim that few others advertise

- **Published accuracy and regression results for our AI, not just bias ratios.** No vendor was found publishing accuracy or regression baselines.
- **Interview grading that never sees the resume.** No vendor advertises resume-blind grading.
- **Resume integrity screening:** timeline overlaps, hidden white text, duplicate resumes. Competitors' fraud checks focus on identity, IP addresses and deepfakes, not on tampering inside the resume.
- **Scoring rules a buyer can inspect,** rather than a black-box match model.
- **Tracing of every AI call (OpenTelemetry), plus tracking of where recruiters overrule the AI.** This is the operational evidence auditors and the EU AI Act's logging rules ask for.

## Regulatory timing

The EU agreement of 7 May 2026 moves the high-risk obligations for hiring AI from 2 Aug 2026 to **2 Dec 2027**. Legal summaries disagree on whether this has been formally adopted, so check the official text on EUR-Lex (sources: Gibson Dunn, "EU AI Act omnibus agreement"; DLA Piper Knowledge). Ashby also cites 2 Dec 2027. If confirmed, we have about 12 months to have an independent audit, fact sheets and candidate opt-out in place before EU buyers require them.

## Related

- Recurring CEO briefs: `briefs/history.md` and the `enterprise-brief` skill.
- Evaluation and tracing work: specs 005, 006 and 007 in `specs/`.
