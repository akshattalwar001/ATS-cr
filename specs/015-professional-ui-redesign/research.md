# Research: Professional UI Redesign

Design source: UI UX Pro Max 2.15.0. Queries used only generic terms, no company or candidate data.

## 1. Visual direction

- **Decision**: "Minimalism & Swiss Style", light only, app-shell layout (sidebar, filter bar, figures, table, detail panel).
- **Rationale**: The skill's match for a recruiting dashboard, listed as best for enterprise apps, with low accessibility risk. It lists dark mode by default as something to avoid here.
- **Alternatives**: Dark refresh, or light with a dark switch (owner chose light only).

## 2. Colour

- **Decision**: The logo's navy `#16193A` for text, neutral greys for surfaces, orange as accent. Main buttons use a deeper orange, `#D4380D`, with white text. Rejections use crimson, warnings amber, success green.
- **Rationale**: The skill suggests blue with an orange accent; the owner keeps orange. White on the logo's orange `#EF4123` measures 3.85:1, below the required 4.5:1, so buttons use the deeper shade and the original stays for the logo and decoration. Crimson keeps rejections distinct from the brand (FR-004), and status always has words.
- **Alternatives**: Blue buttons (against the owner's decision); black text on bright orange (passes, looks less refined).

## 3. Typeface

- **Decision**: IBM Plex Sans for everything (the owner's choice at the checkpoint, after Plus Jakarta Sans and Inter); the typewriter-style font goes. Numbers use tabular figures.
- **Rationale**: The skill's pairing for professional SaaS. One family instead of two. It loads from Google Fonts, as the fonts do today, with the system font as fallback.
- **Check while building**: that its digits line up in tables. If not, table numbers use the system font.
- **Alternatives**: Fira Sans with Fira Code (the skill's data-dashboard pairing; keeps the technical feel we want to leave).

## 4. Menu on narrow screens

- **Decision**: One link list rendered twice: a sidebar, and a native `<details>` menu. CSS shows one of them.
- **Rationale**: Works without scripting and by keyboard; the hidden copy is ignored by screen readers.
- **Alternatives**: A scripted drawer (fails without scripting); wrapping links (today's problem).

## 5. Decision panel

- **Decision**: Sticky right column, 340 pixels, on every tab. It scrolls inside itself if taller than the window.
- **Rationale**: Owner's choice. The skill warns that sticky areas must not hide the focused control, so nothing overlaps it and anchors get scroll padding.

## 6. Tables

- **Decision**: Real tables that scroll inside their own frame on narrow screens. Labels never wrap mid-label. Shortened text is available in full on the linked page.
- **Rationale**: The skill's rules for table handling, compact labels and essential text.
- **Alternatives**: Turning rows into cards on phones (more markup; recruiters are desktop-first).

## 7. Motion

- **Decision**: 150–200 ms colour changes on hover and focus. Entrance animations are removed. The spinner stays, still when reduced motion is requested.
- **Rationale**: The skill's motion level 2 and its "avoid excessive animation". Its scroll-reveal suggestion needs an extra library and adds nothing here.

## 8. No match in the skill's data

- The landing-page search for careers and hiring sites returned nothing. The product search did match "Job Board/Recruitment" (flat and minimal). The careers layout therefore uses that style with the skill's general layout and form rules.

## 9. How it is checked

- **Decision**: Offline tests for tokens, contrast, leftovers and locked wording. Browser checks on a throwaway demo database for sideways scrolling, contrast, names and labels.
- **Rationale**: Tests must run offline, and layout needs a real browser. No new package is needed.
