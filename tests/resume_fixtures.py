"""Synthetic resumes (no real person's data) for the formatter tests. Each value is the text a file would extract to."""

TYPICAL = """Jordan Sample
jordan.sample@example.com | +1 555 0100 | Springfield

PROFESSIONAL SUMMARY
Backend engineer with eight years of experience building data services and internal tools for finance teams.

WORK EXPERIENCE
Acme Corp
Senior Software Engineer
Jan 2019 - Present
- Led a team of four building a payments reconciliation service in Python.
- Reduced nightly batch time from six hours to ninety minutes.
Beta Systems
Software Engineer
Mar 2015 - Dec 2018
- Built REST APIs used by twelve internal teams.
- Migrated reporting from spreadsheets to PostgreSQL.

EDUCATION
BSc Computer Science, State University
2011 - 2015

SKILLS
Python, SQL, Docker, AWS, Git

CERTIFICATIONS
AWS Certified Developer

PROJECTS
Open-source ledger library
2020 - 2021
- Maintained a small library used by community projects.

LANGUAGES
English, Spanish
"""

ONE_LINE_ENTRIES = """Riley Example
riley@example.com

Experience
Data Analyst, Northwind  Feb 2021 - Present
- Built dashboards for the sales team.
Junior Analyst, Contoso  Jun 2018 - Jan 2021
- Cleaned and joined data from three systems.

Education
MSc Statistics, City University  2016 - 2018

Skills
SQL, Excel, Tableau
"""

NO_HEADINGS = """Sam Plain
Experienced operations manager who has run warehouse teams across three regions and cut shipping errors by a third
while keeping costs flat over four consecutive years. Comfortable with planning, budgeting and hiring.
Worked at Fabrikam 2017 - 2022 and before that at Litware.
"""

ODD_ORDER = """Alex Order
alex@example.com

Skills
Python, Go, Kubernetes

Education
BEng Software Engineering, Tech Institute
2009 - 2013

Work History
Platform Engineer, Initech  Aug 2017 - Present
- Runs the deployment platform for forty services.
Systems Engineer, Hooli  Sep 2013 - Jul 2017
- Maintained build servers and monitoring.

Summary
Platform engineer who likes boring, reliable infrastructure.
"""

LEFTOVER_BEFORE_HEADING = """Taylor Mixed
taylor@example.com

I am a hardworking person who loves solving problems and working with others across the company every single day
and who has been asked by many managers to take on difficult projects.

Experience
Support Lead, Globex  2019 - Present
- Ran the support desk.

Interests
Hiking, chess
"""

NEAR_EMPTY = """Pat Blank
pat@example.com
"""

BULLETS_AND_UNICODE = """Morgan Café
morgan@example.com

Experience
Senior Designer, Studio Ñandú  Oct 2020 - Present
• Designed the identity for a regional bakery chain.
• Ran weekly critiques with the product team.
Designer, Studio Ñandú  Jan 2017 - Sep 2020
• Produced packaging mock-ups.

Education
BA Design, Arts College  2013 - 2017
"""

ALL = {
    "typical": TYPICAL, "one_line_entries": ONE_LINE_ENTRIES, "no_headings": NO_HEADINGS, "odd_order": ODD_ORDER,
    "leftover": LEFTOVER_BEFORE_HEADING, "near_empty": NEAR_EMPTY, "unicode": BULLETS_AND_UNICODE,
}
