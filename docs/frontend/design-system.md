# RepoGraph Design System

Canonical visual language, color tokens, typography, iconography, and component standards for the **RepoGraph** frontend (`frontend/`).

Live interactive reference: **`/design`**

---

## 1. Core Brand Palette

RepoGraph's dark-first architectural intelligence UI is anchored on four locked colors:

| Swatch | Token | Hex | Role |
| :--- | :--- | :--- | :--- |
| **Abyss** | `--color-navy-950` / `--surface-canvas` | `#070D21` | Primary canvas, code inspector well, recessed inputs |
| **Midnight** | `--color-navy-800` / `--surface-panel` | `#0F1B43` | Elevated cards, modals, inspector panels, floating overlays |
| **Signal Green** | `--color-signal-500` / `--accent-primary` | `#389440` | Primary CTAs, active selections, ready status, positive actions |
| **Royal Cobalt** | `--color-cobalt-600` / `--accent-secondary` | `#121192` | Secondary CTAs, brand mark, active cobalt pills, emphasis fills |

### Complete Tonal Scales

#### Navy Scale (Surfaces, Borders & Ink)
| Step | Hex | Usage |
| :--- | :--- | :--- |
| `navy-950` | `#070D21` | **Anchor** — Graph canvas, code viewer, deepest inset |
| `navy-900` | `#0A122E` | Shell chrome (top bar, sidebar frame, recessed wells) |
| `navy-800` | `#0F1B43` | **Anchor** — Cards, modals, panels, popovers |
| `navy-700` | `#16265A` | Hover states, active list rows, secondary buttons |
| `navy-600` | `#203575` | Subtle borders, pressed fills, chip surfaces |
| `navy-500` | `#2E4794` | Interactive hover borders, scrollbar thumbs |
| `navy-400` | `#4A65B5` | Muted icons, subtle dividers |
| `navy-300` | `#7E94D4` | Muted metadata, captions, inactive tabs |
| `navy-200` | `#B8C5EA` | Secondary body copy |
| `navy-100` | `#E0E7FA` | High-emphasis body copy |
| `navy-50`  | `#F4F7FF` | Primary ink, headings, high-contrast labels |

#### Signal Green Scale (Primary Actions & Ready States)
| Step | Hex | Usage |
| :--- | :--- | :--- |
| `signal-950` | `#091E0D` | Deep tint surface |
| `signal-900` | `#113617` | Subtle success/active badge fill |
| `signal-800` | `#1B5223` | Tinted border / active outline |
| `signal-700` | `#256E2E` | Pressed primary CTA |
| `signal-600` | `#2E8136` | Deep CTA border / shadow edge |
| `signal-500` | `#389440` | **Anchor** — Primary CTA fill, status ready |
| `signal-400` | `#4DB556` | Primary CTA hover, active green icon on dark navy |
| `signal-300` | `#74CD7B` | Accessible green text/labels on `#0F1B43` |
| `signal-200` | `#A6E2AB` | Soft highlight text |
| `signal-100` | `#D6F4D8` | High-contrast light tint |
| `signal-50`  | `#EFFBF0` | Ultra-light tint |

#### Royal Cobalt Scale (Secondary Brand & Interactive Emphasis)
| Step | Hex | Usage |
| :--- | :--- | :--- |
| `cobalt-950` | `#080745` | Deep cobalt surface |
| `cobalt-900` | `#0C0B63` | Tinted badge background |
| `cobalt-800` | `#0F0E7A` | Pressed cobalt button |
| `cobalt-600` | `#121192` | **Anchor** — Secondary CTA fill, brand mark, active pills |
| `cobalt-500` | `#2325BD` | Hover cobalt button, active border accent |
| `cobalt-400` | `#484CE0` | Focus rings, active underlines, graph edges |
| `cobalt-300` | `#787DF2` | Accessible cobalt text & icons on `#0F1B43` |
| `cobalt-200` | `#A8ACFA` | Soft cobalt badge text |
| `cobalt-100` | `#D4D7FD` | High-contrast cobalt text |
| `cobalt-50`  | `#EEF0FF` | Ultra-light cobalt tint |

#### Semantic Diagnostic & Blast-Radius Accents
| Semantic Role | Text / Stroke | Solid | Surface Tint | Usage |
| :--- | :--- | :--- | :--- | :--- |
| **Warning / Bridge** | `#F5B73B` | `#D99316` | `#2B2110` | Cross-repo `CALLS_API` edges, cycles, indexing pulse, Medium risk |
| **Danger / Critical** | `#F05B6C` | `#D9384D` | `#2D1120` | Destructive actions, failed jobs, Orphan routes, Hop 1 blast radius, Critical risk |
| **Info / Indirect** | `#56B4F9` | `#268FE0` | `#0D2545` | Hop 3+ blast nodes, inheritance edges, informational callouts |

---

## 2. Typography

- **Primary Family**: `Plus Jakarta Sans` (self-hosted via `@fontsource-variable/plus-jakarta-sans`).
- **Monospace Family**: `JetBrains Mono` (self-hosted via `@fontsource-variable/jetbrains-mono`) for code blocks, HTTP routes, file paths, hex codes, and telemetry.
- **Type Scale**:
  - **Display**: `32px / 1.15`, `800 ExtraBold`, `-0.025em`
  - **H1**: `24px / 1.2`, `700 Bold`, `-0.02em`
  - **H2**: `18px / 1.3`, `700 Bold`, `-0.015em`
  - **H3**: `15px / 1.35`, `600 SemiBold`, `-0.01em`
  - **Body**: `14px / 1.55`, `400–500 Regular/Medium`
  - **UI Compact**: `13px / 1.45`, `500 Medium`
  - **Micro / Eyebrow**: `11px / 1.3`, `700 Bold`, `uppercase`, `+0.08em`
  - **Code / Telemetry**: `12px / 1.55`, `JetBrains Mono`, `tabular-nums`

---

## 3. Iconography (`@remixicon/react`)

All icons MUST be imported from `@remixicon/react`:
- **Line icons** (`Ri*Line`) for standard navigation, toolbars, inputs, and action buttons (`14px`–`18px`).
- **Fill icons** (`Ri*Fill`) for brand marks, active tab indicators, diagnostic alerts, and status chips.

---

## 4. Graph Visualization Mapping (Cytoscape.js)

- **Repository Node Colors**: Signal Green (`#389440`), Royal Cobalt Light (`#484CE0`), Azure (`#268FE0`), Amber (`#D99316`), Emerald Bright (`#4DB556`), Cobalt Bright (`#787DF2`).
- **Node Shapes**: Hexagon (`api_endpoint`), Round-Rectangle (`component`), Ellipse (`function`), Octagon (`class`), Rectangle (`file`).
- **Cross-Repo Contract Edge (`CALLS_API`)**: Animated dashed Amber (`#F5B73B`) with monospace route label on `#070D21` pill.
- **Blast Radius Hop Rings**: Target `#F5B73B`, Hop 1 `#F05B6C`, Hop 2 `#FB923C`, Hop 3 `#56B4F9`, Hop 4+ `#787DF2`.

---

## 5. Elevation, Borders & Geometry

- **Radii**: `4px` (kbd/code), `6px` (controls/buttons/inputs), `10px` (cards/panels), `14px` (modals/overlays).
- **Borders**: `1px solid #1C2D63` default; `1px solid #2B4188` interactive hover.
- **Depth**: Layered navy values (`#070D21` → `#0A122E` → `#0F1B43` → `#16265A`) paired with subtle top hairline highlights (`inset 0 1px 0 rgba(244, 247, 255, 0.05)`) and deep abyssal shadows (`rgba(3, 7, 20, 0.55)`).
