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

## Direction: engraved in blue ink
Chosen by the owner on 2026-12-24, from two references: the Social Impact Capital home page (blue toile engraving around
a light serif headline) and a blue engraved coast used as a footer scene. It replaces the painted ceiling of 2026-12-23.

The style and page structure follow the references. The artwork is ours: Gemini drew it, `scripts/cut_art.py` cuts it
into transparent single-ink pieces in `web/public/art/`. A winged seer with a magnifying glass, a man in a deerstalker
following beetles, a lynx, an owl and beetles stand for the search for bugs. The footer is the coast of Troy, Cassandra's city.

The hero pieces are separate images placed with one shared unit (`--u` in `hero.css`), so the scene fits any screen.

Sizes, set by the owner on 2026-12-24: the blue frame around the hero stays, "How it works" is a grid of six small plates, and at
desktop width the proof section and the footer each take well under one screen.

## Idea: the thread
Cassandra's claim is tied to a line of code. The quoted line is printed in solid blue and a thin blue thread connects it
to the claim. When an agent breaks, the thread lets go and the cell turns to hatching.

## Tokens
| Token | Value | Use |
|---|---|---|
| blue | `#2626C6` | The one ink: art, headlines, rules, verified lines |
| ink | `#15154F` | Body text |
| paper | `#F9F9FB` | Page |
| cream | `#EFE7D7` | Footer only |
| vermilion | `#D2341A` | Reported bugs only |
| mist | `#D3D3F0` | Quiet lines |

Not checked = diagonal hatching plus a text label, so state never depends on colour alone.
Type: Libre Caslon Display (headlines, uppercase, never small), Schibsted Grotesk (text), JetBrains Mono (code), all self-hosted.
No shadows, glass, gradients, glow, or rows of icon cards.

## Motion
1. Lenis: smooth page scroll, off on touch and for reduced motion.
2. GSAP ScrollTrigger: the hero thread draws from claim to line, 700 ms, `power2.out`.
3. CSS: cell and panel changes, 180 ms ease-out. GSAP: "break an agent" releases threads over 350 ms.

Reduced motion shows every end state at once.

## Words
Say "checked, quote verified", never "safe" or "secure". Always show sample size beside a number.
