# RepoGraph Design System

Canonical visual language, color tokens, typography, iconography, and component standards for the **RepoGraph** frontend (`frontend/`).

Live interactive reference: **`/design`**

---

## 1. Core Brand Palette & Restraint Budget

RepoGraph's quiet, dark-first architectural UI is anchored on four locked colors, with ninety percent of the screen held in Abyss and Midnight Navy surfaces and desaturated neutral ink:

| Swatch | Token | Hex | Budget | Role |
| :--- | :--- | :--- | :--- | :--- |
| **Abyss** | `--color-canvas` / `--color-navy-950` | `#070D21` | ~70% | Workspace ground, Cytoscape canvas, code inspector well, recessed inputs |
| **Midnight Navy** | `--color-surface` / `--color-navy-800` | `#0F1B43` | ~20% | Elevated panels, modals, inspector headers, floating overlays |
| **Signal Green** | `--color-signal-500` | `#389440` | <5% | Single primary CTA per view, ready status dot, target code line highlight |
| **Royal Cobalt** | `--color-cobalt-600` | `#121192` | <5% | Brand mark, AI secondary CTA, low-opacity active tints, keyboard focus rings |

### Quiet Surface Elevation Spectrum
| Step | Token | Hex | Usage |
| :--- | :--- | :--- | :--- |
| `00` | `bg-canvas` | `#070D21` | **Anchor** — Default ground, graph viewport, code viewer, inputs |
| `01` | `bg-shell` | `#090F26` | Top navigation bar, sidebar rail, inspector container |
| `02` | `bg-surface-subtle` | `#0C1534` | Resting cards, specimen stages, diagnostic items |
| `03` | `bg-surface` | `#0F1B43` | **Anchor** — Elevated panels, modals, floating controls |
| `04` | `bg-surface-raised` | `#152352` | Hovered rows, pressed secondary buttons |

### Desaturated Cool-Slate Ink & Hairline Borders
Avoid saturated blue borders or blue-tinted secondary text. Use translucent cool-white hairlines and desaturated silver-slate ink so framing recedes quietly:

| Role | Token | Value | Usage |
| :--- | :--- | :--- | :--- |
| Primary Ink | `text-ink-primary` | `#F5F7FA` | Headings, active labels, symbol names |
| Secondary Ink | `text-ink-secondary` | `#AEB6C8` | Body copy, descriptions, neutral metadata |
| Muted Ink | `text-ink-muted` | `#6E7891` | Captions, file paths, inactive tabs |
| Subtle Ink | `text-ink-subtle` | `#4B556B` | Line numbers, placeholders |
| Hairline Border | `border-border-hairline` | `rgba(232, 238, 252, 0.07)` | Section dividers, table rules, matrix grids |
| Subtle Border | `border-border-subtle` | `rgba(232, 238, 252, 0.11)` | Resting inputs, elevated cards |
| Strong Border | `border-border-strong` | `rgba(232, 238, 252, 0.20)` | Hovered controls, active borders |

### Accent Scales & Semantic Signals
- **Signal Green (`signal-*`)**: `950 #091B0D`, `900 #102F17`, `800 #1A4B24`, `700 #246831`, `600 #2E7F3B`, **`500 #389440` (Anchor)**, `400 #4AB053`, `300 #75CA7C`, `200 #A8E1AD`, `100 #D7F3DA`, `50 #F0FBF1`.
- **Royal Cobalt (`cobalt-*`)**: `950 #08083B`, `900 #0C0C58`, `800 #0F0F75`, **`600 #121192` (Anchor)**, `500 #2325B8`, `400 #4C51DE`, `300 #7E83F0`, `200 #B4B8FA`, `100 #DCDFFD`, `50 #F0F1FF`.
- **Semantic Accents**:
  - **Bridge Amber (`bridge-400 #EAB33F`)**: Cross-repo `CALLS_API` dashed edges, cycles, indexing pulse.
  - **Alert Crimson (`crimson-400 #E96071`)**: Direct Hop 1 blast impact, orphaned routes, destructive confirmations, Critical/High risk.
  - **Trace Azure (`azure-400 #5BAFEF`)**: Hop 3+ blast boundary, class `INHERITS` edges.

---

## 2. Typography

- **Primary UI & Display**: Self-hosted `Plus Jakarta Sans` (`@fontsource-variable/plus-jakarta-sans`).
- **Code, Routes & Telemetry**: Self-hosted `JetBrains Mono` (`@fontsource-variable/jetbrains-mono`), always with `tabular-nums` on counts, line numbers, and query latencies.
- **Scale**: Display `32px / 1.12` (`700`, `-0.03em`), H1 `22px / 1.25` (`700`, `-0.02em`), H2 `16px / 1.35` (`600`, `-0.015em`), Body `14px / 1.60` (`400`), Label `11px / 1.30` (`600`, uppercase, `+0.08em`), Mono `12px / 1.50`.

---

## 3. Iconography (`@remixicon/react`)

- Import exclusively from `@remixicon/react` (zero `lucide-react`).
- Use `Line` variants (`Ri*Line`) for controls and navigation; `Fill` variants (`Ri*Fill`) for status signals, active states, and the brand mark.

---

## 4. Layout & Restraint Rules

- Avoid box-in-box nesting: group sections with generous spacing and `border-border-hairline` dividers rather than wrapping every item in bordered cards.
- One primary Signal Green CTA leads each view; secondary toolbar and navigation controls stay in Midnight Navy, soft Cobalt tints, or hairline outlines.
- System banners use a quiet dark surface with a `2px` left semantic accent strip (`AlertBanner`).
