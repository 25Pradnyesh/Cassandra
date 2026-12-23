# Design

Reference sites were opened on 2026-12-23 for principles only. No layouts, assets, text or components are copied.

| Site | What we saw | What we take |
|---|---|---|
| Linear | Near-black page, large tight headline, real product window as the hero | The report itself is the hero |
| Dune | One saturated colour field, mono capital labels, big plain numbers | A bold field colour; numbers with units |
| Lenis | One flat full-screen colour before content | Confidence in flat colour; calm scroll |
| GSAP | Huge cream type building letter by letter | Type that arrives in order |
| Motion | Code and install command as interface, one yellow action | One loud accent, used rarely |
| React Bits | Editor window with live presets | Let visitors change something real |

## Hero: the painted ceiling
Chosen by the owner on 2026-12-23. Cassandra is a figure from Greek myth, so the home page opens on a Baroque ceiling
where robed figures hunt beetles (bugs) with magnifying glasses, a lantern, a net, a jar and a laptop. The headline sits
in the open sky at the centre. The owner's reference was a video studio's site with camera crews; ours is an original
painting made with Gemini's image generator, not a copy. Two files: `web/public/ceiling.webp` (wide) and
`ceiling-tall.webp` (upright phones and tablets). The interactive demo comes straight after it.

## Idea: the thread
Cassandra's claim is tied to a line of code. A marigold highlighter runs over the exact quoted line and
a thin thread connects it to the claim. When an agent breaks, the thread lets go and the cell turns to
hatching. That is the only animated signature effect.

## Tokens
| Token | Value | Use |
|---|---|---|
| aegean | `#1437D6` | Section field, tint of the painted sky |
| ink | `#0A0F24` | Text, code window, footer |
| paper | `#F5F7FC` | Reading sections |
| marigold | `#FFC83D` | Verified line. Nothing else |
| vermilion | `#E5391B` | Findings only |
| mist | `#C9D2EA` | Borders |

Not checked = diagonal hatching plus a text label, so state never depends on colour alone.
Type: Schibsted Grotesk (UI, headlines, tight tracking) and JetBrains Mono (code, labels), self-hosted.
Corners 4 px. Borders 1 px. No shadows, glass, gradients, glow, or rows of icon cards.

## Motion
1. Lenis: smooth page scroll, off on touch and for reduced motion.
2. GSAP ScrollTrigger: the hero thread draws from claim to line, 700 ms, `power2.out`.
3. GSAP ScrollTrigger: pipeline steps advance with scroll, no scroll-jacking.
4. Motion: cell and panel changes, 180 ms ease-out; "break an agent" releases threads over 350 ms.

Reduced motion shows every end state at once.

## Words
Say "checked, quote verified", never "safe" or "secure". Always show sample size beside a number.
