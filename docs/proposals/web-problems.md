# Cassandra web: accessibility, small-screen and speed audit

Read-only. web/ was not edited. Method: headless Edge (fresh temp profile) over DevTools protocol against localhost:5173;
speed on a production build (.swarm/reviews/dist) served by `vite preview`, throttled to 1.6 Mbps, 150 ms, 4x CPU.
The live-audit form was tested with a faked /api (no real audit ran). No axe/Lighthouse (not installed). No screen
reader or real phone was used. Paths are under web/.

Counts: Critical 0, High 2, Medium 6, Low 7.

## Problems, ranked by effect on a visitor

### 1. High. The audit panel shuts itself when an audit finishes or fails (WCAG 3.3.1, 4.1.3)
src/components/LiveAudit.tsx:111 `open={job ? true : undefined}`. When the job ends React removes `open`, so the panel
collapses and hides "Done. The report is open below." or "The audit failed. ..." along with the form.
Reproduced: open panel, submit, answer the poll with status=error: `details.open` goes true to false.
Fix: `open={job || note ? true : undefined}`.

### 2. High. On a phone, tapping a grid cell shows no visible answer (usability, not a WCAG failure)
Report, 390x844: after a tap the answer box starts at y=1035, below the screen. Only the code panel moves.
Home (src/components/Hero.tsx:209, stack rules src/styles.css:272-277): the claim is 660 px above the grid, so it is
off screen once the lower rows are in view.
Fix: below 1024 px, scroll the answer into view on pick (`block: 'nearest'`), or place a short answer line next to the grid.

### 3. Medium. LCP about 3.5 s on the throttled home page (speed)
FCP 2.1 s, LCP 3.5-3.6 s (390 and 1280). The LCP element is the ceiling image (231/245 KB), requested only at 1.6 s,
after the 171 KB (gzip) script has run. index.html:11 preloads JSON but not the image.
Fix: two `<link rel="preload" as="image" fetchpriority="high" media="...">` in index.html matching Hero.tsx:155-157.
Also: recompress the two webp files and offer a smaller tall one; 1344x756 is also upscaled on large screens.

### 4. Medium. Run commands are cut off, on desktop too
src/styles.css:212 `white-space: pre`. At 390 px one command shows 266 of 784 px; at 1280 px 584 of 784.
A visitor cannot read what they are about to run without scrolling sideways.
Fix: `white-space: pre-wrap; overflow-wrap: anywhere`.

### 5. Medium. Focus moves to the page body when the audit starts (2.4.3)
src/components/LiveAudit.tsx:122: the focused submit button becomes `disabled`; activeElement is BODY.
Fix: use `aria-disabled` and return early in `submit` while a job runs.

### 6. Medium. Focus ring on the selected report choice is 2.3:1 (1.4.11 / 2.4.7)
src/styles.css:35 + 226: `outline: currentColor` is ink on that button, drawn on blue. Seen with Tab on #/report.
Fix: `.choices button:focus-visible { outline-color: var(--paper); }`.

### 7. Medium. Following "Open the full report" leaves focus on the body, nothing announced (2.4.3) [manual]
src/App.tsx:38-43. Confirmed: activeElement is BODY, only the title changes. Choosing the other sample also seems
silent, because `role="status"` (ReportPage.tsx:143) is mounted already filled.
Fix: focus the new h1 (`tabIndex={-1}`) on route change; keep one status element mounted and change its text.
Test: NVDA + Firefox or Edge, VoiceOver + Safari. Expected: page heading, then the new counts.

### 8. Medium. The grid can end up with two Tab stops (2.4.3)
src/components/Matrix.tsx:41-44 writes tabIndex on the DOM, React writes it at :72. Arrow right twice, then click
another cell: two cells have tabIndex 0 (indices 5 and 40).
Fix: hold the roving position in state and drop the DOM writes.

### 9. Low. Report grid scrolls sideways even at 1280 px
9 columns need 591 px in 557; the last one is clipped (also 533/358 at 390, and the home grid 335/268 at 320).
Allowed for data tables by 1.4.10, but the owner's list wants no sideways scrolling.
src/styles.css:133: `min-width: 42px` fits this sample at 1280; wider contracts still scroll.

### 10. Low. Home structure (1.3.1, 2.4.6)
The h1 and the whole demo sit in `<header>`, `<main>` starts at "How it works" (Hero.tsx:152, Landing.tsx:209), so
"jump to main" skips the demo. Headings run h1, h3 (Claim.tsx:22), h2.
Fix: put the demo inside main and add a visually hidden h2 above it.

### 11. Low. Five command blocks are Tab stops with no name or role (4.1.2)
src/components/Landing.tsx:198. Fix: after item 4 nothing scrolls, so remove `tabIndex={0}`.

### 12. Low. 320 px: "Open the full report" is off centre and leaves the painted circle
src/styles.css:45 (`nowrap`) with :64: the button is 201 px in a 171 px column.
Fix: `.oculus .button { white-space: normal; }`.

### 13. Low. White "!" on vermilion is 3.97:1 at 18 px bold (1.4.3 wants 4.5:1 below 18.66 px)
src/styles.css:146 and :150 (17 px). The cell has an accessible name, so only sighted low-vision users are affected.
Fix: 19px.

### 14. Low. Live regions may be too chatty [manual]
Hero.tsx:172 makes the whole claim sheet polite, ReportPage.tsx:168 the whole detail box. Each pick may read the full
claim. Test with NVDA; if long, announce one summary line instead.

### 15. Low. 508 KB script (171 KB gzip) in one chunk
React, Motion, GSAP, ScrollTrigger and Lenis all load before anything paints; Vite warns. index.html has no content
without JavaScript. Consider dropping one animation library in the rebuild.

## What is fine
- No page-level horizontal overflow at 320, 390, 640, 720, 844, 1024 or 1280 on all three routes.
- No target under 24x24 px in the states tested.
- Tab order follows the page; every stop had a visible outline; no keyboard trap; no focused element hidden under the
  sticky source on the 390 report. Grid: arrows move, Enter selects, cells have full names.
- Controls and images checked in the accessibility tree are named (the only unnamed gridcell is the empty corner).
  `lang`, titles, labels on the live form, role=alert for report errors.
- Text contrast passes everywhere else: lowest normal text 5.8:1; paper on blue 7.7:1; quoted line 12.3:1.
  Headline over the painting is about 5.3:1 median, 3.2:1 at the 1st percentile.
- State is not colour only: text, hatching, "!", left bars, hidden "(quoted line)" text.
- Reduced motion: no Lenis, no running animations, thread and pipeline rails shown complete.
- CSS 8.4 KB gzip; only the two Latin fonts load (88 KB), self-hosted; sample JSON about 4 KB gzip and preloaded.
- CLS 0.001-0.014, except 390 report 0.093 (still under 0.1). No console messages in the production build.

## Not checked
Real phones (touch, iOS Safari sticky and 34vh, momentum scroll); any screen reader; Safari and Firefox; forced-colors;
text-only zoom and text spacing (1.4.12); drag and drop; opening a user's own report file; copy button with a real
clipboard; a real audit against the API; scroll position after Back; non-text contrast of every hatch and border.
