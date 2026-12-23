# ATS Design Guide

Generated with UI UX Pro Max 2.15.0 (`"recruiting HR SaaS dashboard professional" --design-system`, variance 3, motion 2, density 7) on 2026-12-23, then adjusted to the owner's decisions (specs/015). This file is the source of truth for every page. Do not regenerate it with `--force`: that would drop the decisions below.

## Direction

- **Style**: Minimalism & Swiss Style. Light only.
- **Layout**: app shell. Sidebar, filter and search bar, figures, main table, detail panel. Made for scanning, not for marketing.
- **Avoid**: dark mode, excessive animation, decorative gradients and glows, typewriter-style labels.

## Where this differs from the skill's suggestion

| Skill suggested | We use | Why |
|---|---|---|
| Blue primary, orange accent | Navy text and orange accent from the logo | Owner's decision: keep the brand |
| Orange button with black text | Deeper orange with white text | Cleaner look, passes contrast |
| Red for destructive | Crimson | Must not be confusable with the brand orange (FR-004) |
| Card shadow and lift on hover | Border, no shadow, no lift | Cards here are not clickable; crisp borders suit the style |
| Scroll-reveal animation | None | Needs an extra library and slows scanning |

## Colour tokens

Defined once at the top of `app/static/style.css`. Nothing else uses a raw colour.

| Token | Value | Use |
|---|---|---|
| `--bg` | `#F7F8FA` | Page background |
| `--surface` | `#FFFFFF` | Cards, tables, fields, sidebar |
| `--sunk` | `#EEF0F4` | Table heads, tracks, hover |
| `--line` | `#E1E4EB` | Dividers and card borders |
| `--field-line` | `#868DA0` | Field and checkbox outlines (3:1) |
| `--ink` | `#16193A` | Headings and text (logo navy) |
| `--muted` | `#4B5267` | Secondary text |
| `--dim` | `#636A7E` | Hints, table heads |
| `--brand` | `#EF4123` | Logo and decoration only, never text or behind text |
| `--action` / `--action-hover` | `#D4380D` / `#A92A0B` | Main button, active menu mark |
| `--focus` | `#2A4A8B` | Focus ring, text links |
| `--ok` / `--ok-bg` / `--ok-fill` | `#12693F` / `#E8F6EE` / `#1F8A55` | Success |
| `--warn` / `--warn-bg` / `--warn-fill` | `#7A4B00` / `#FFF6DF` / `#B97400` | Needs attention |
| `--bad` / `--bad-bg` / `--bad-fill` | `#A3123A` / `#FDECF1` / `#C2184B` | Rejection, error, delete |
| `--info-bg` | `#EBF1FC` | Neutral notice, selected item |

Text on any of these backgrounds is at least 4.5:1; outlines and meters at least 3:1.

## Type

- **Family**: IBM Plex Sans, 400 to 700 (headings and figures 600), falling back to the system font. Figures are tabular. Chosen by the owner at the T018 review (2026-12-23) for a corporate, finance feel (the skill's "Financial Trust" pairing), after Plus Jakarta Sans and Inter.
- **Scale**: 12, 13, 14 (workspace body), 16 (public body, all fields on phones), 20, 24 (workspace title), 32 and up (careers headings). Nothing under 12.
- **Labels**: sentence case, weight 600. No all-capitals labels, no letter-spacing.
- **Line height**: 1.5 for text, 1.2 for headings. Reading width at most 70 characters.

## Space and shape

- **Spacing**: 4, 8, 12, 16, 24, 32, 48, 64.
- **Radius**: 6 for labels, 8 for controls, 12 for cards.
- **Borders**: 1 pixel. Shadow only on things that float (dropdowns, menus).
- **Layers**: content 0, sticky 10, dropdown 20, menu 30.

## Components

- **Buttons**: 36 high (44 on touch). One main button (`primary`) per area; others are white with a border. Reject and delete are crimson outline, never solid beside a main button. Disabled while working.
- **Status labels**: always words, one line, never wrapped. Decisions filled, suggestions outlined.
- **Tables**: head on `--sunk`, rows about 56 high, numbers right-aligned, one hover tint. Scrolls inside its own frame.
- **Fields**: label above, hint below, error beside the field. Placeholder is never the only label.
- **Notices**: tinted background with a left border and words saying what happened and what to do next.
- **Tabs**: underline style, with counts. The current one is marked for screen readers.
- **Empty states**: one line saying what is missing, one saying what to do.
- **Icons**: one line-icon set (24 grid, 1.7 stroke), hidden from screen readers when beside text. No emoji.
- **Motion**: 150 to 200 ms colour changes only; none when reduced motion is requested.

## Pages

- **Dashboard**: action row (New job is the main button), search, one strip of figures with those needing action first, job table, then "Demo data" at the bottom.
- **Candidate list**: status tabs, one filter bar, table with Candidate, Score, Experience, Required skills, Suggested, Decision.
- **Candidate page**: name and contact line, tabs and content on the left, sticky decision panel (340 wide) on the right; above the tabs under 1100.
- **Careers**: calm heading, plain role list, form beside the description on wide screens and below it on phones, 16-pixel text.
- **Interview room**: one narrow column, one question at a time, clear steps, nothing competing with the answer.

## Checklist before a page is done

- [ ] Only tokens: no raw colours and no inline styles, except values that come from data
- [ ] Text 4.5:1, outlines and meaningful icons 3:1
- [ ] Every control has a name and a visible label, works by keyboard and shows focus
- [ ] Nothing sticky covers the focused control
- [ ] No sideways page scroll at 375, 768, 1024 and 1440
- [ ] Touch controls at least 44 high, 8 apart
- [ ] Status in words, same words and look as everywhere else
- [ ] One main button per area
- [ ] Long names, titles, emails and skills do not break the layout
- [ ] Empty, loading, failed and finished states checked
- [ ] Reduced motion respected
- [ ] Everything in the UI contract still there
