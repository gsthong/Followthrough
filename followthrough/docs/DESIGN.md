# FOLLOWTHROUGH Design System — Precision Commitment Ledger

> **Architecture & Aesthetic Thesis:** A high-craft **Precision Commitment Ledger** on crisp cool-slate surfaces (`#F4F5F7` canvas, `#FFFFFF` structured sheets, `#0F172A` deep slate focal bands), anchored by one semantic action accent (**Precision Cobalt `#1548D8`**) and archival evidence highlighting (**Amber `#FEF3C7` / `#D97706`**). Designed strictly against AI-slop templates, calibrated from empirical reverse-engineering of productivity, inbox-triage, developer-review, and data-ledger tools (Linear Light, Attio, Vercel, Plain, Granola, GitHub, Plane, Notion, n8n, Retool, Cal.com) and RYUX quality gates.

---

## 1. Visual Language & Surface Separation

1. **Two Distinct Surface Modes (`Persuade` vs. `Operate`):**
   - **Operate (`/`, `/inbox`, `/tasks`, `/workflow`, `/assistant`, `/capture`, `/projects`, `/meetings`, `/decisions`, `/nhan-su`, `/integrations`, `/settings`):** Dense, scannable operational workspace with a `52px` sticky topbar, `232px` left rail, crisp `1px solid var(--border)` structural dividers, `>= 12px` typography everywhere, and immediate data visibility above the fold.
   - **Persuade (`/gioi-thieu`, `/join`, empty `Welcome`):** Generous editorial rhythm, upright structured proof artifact (zero tilted cards), explicit truth disclosure, and `#0F172A` closing action band.
2. **Authentic Brand Mark (`RX-AS-11`):**
   - Preserve the existing 3-bar skewed `-13deg` `followthrough.` logomark colored in `--accent` (`#1548D8`).
3. **Zero Lavender Wash & Zero Resting Drop-Shadows:**
   - All resting cards and panels separate via surface step (`#F4F5F7` vs `#FFFFFF` vs `#F8F9FA`) and `1px` hairlines (`#E4E7EC`), never blurry shadows (`0 4px 20px`) or purple/lilac fills.
   - Elevation shadow (`--shadow-overlay`) is reserved exclusively for floating layers: Drawers, Modals, and Toasts.

---

## 2. Color Tokens & Verified WCAG 2.1 Contrast (`AA/AAA`)

| Semantic Token | Value | Contrast Benchmark | Usage Role |
| --- | --- | --- | --- |
| `--bg-canvas` | `#F4F5F7` | — | Global application workspace canvas |
| `--bg-rail` | `#FBFBFC` | — | Navigation sidebar rail |
| `--bg-surface` | `#FFFFFF` | — | Panels, drawer surface, task rows, cards |
| `--bg-subtle` | `#F8F9FA` | — | Table headers, secondary panels, muted bars |
| `--bg-sunken` | `#ECEFF3` | — | Kanban column rails, input wells |
| `--surface-focal` | `#0F172A` | `#F8FAFC` on `#0F172A`: **17.06:1 (AAA)** | Primary capture spotlight & editorial closing bands |
| `--focal-ink` | `#F8FAFC` | **17.06:1 (AAA)** | Headings & primary labels on focal dark slate |
| `--focal-muted` | `#CBD5E1` | **12.02:1 (AAA)** | Supporting copy on focal dark slate |
| `--border` | `#E4E7EC` | — | Primary `1px` hairline structural borders & dividers |
| `--border-strong` | `#CBD2D9` | — | Interactive input borders, secondary button borders |
| `--ink` | `#0F172A` | **17.85:1** on `#FFF` (**AAA**) | Primary headings, task titles, quotes, numerals |
| `--ink-2` | `#334155` | **10.35:1** on `#FFF` (**AAA**) | Prose copy, labels, sidebar nav items, owners |
| `--ink-3` | `#526075` | **6.39:1** on `#FFF` / **5.85:1** on `#F4F5F7` (**AA+**) | Metadata, captions, timestamps, table headers |
| `--accent` | `#1548D8` | **7.12:1** with `#FFF` (**AAA**) | Primary CTA, active rings, brand mark dot & bars |
| `--accent-hover` | `#1037A8` | **9.84:1** with `#FFF` (**AAA**) | Hover state of primary CTA |
| `--accent-soft` | `#EFF4FF` | `--accent-ink` `#133EA8` on `--accent-soft`: **8.35:1 (AAA)** | Active navigation item, selected option tint |
| `--accent-ink` | `#133EA8` | **8.35:1** (**AAA**) | Text inside soft-accent highlights & selected chips |
| `--accent-border` | `#BFDBFE` | — | Focus outlines & selected option border |
| `--quote-bg` | `#FEF3C7` | `#0F172A` on `#FEF3C7`: **16.03:1 (AAA)** | Verbatim source quote highlight band |
| `--quote-line` | `#D97706` | — | 3px left / 2px underline indicator for verbatim proof |
| `--done-fg` / `--done-bg` / `--done-border` | `#156A43` / `#ECFDF3` / `#A7F3D0` | **6.27:1 (AA)** | Completed (`done`), `accepted`, `connected`, `+` new diff |
| `--info-fg` / `--info-bg` / `--info-border` | `#1D4ED8` / `#EFF6FF` / `#BFDBFE` | **6.16:1 (AA)** | `in_progress`, live AI verified status |
| `--warn-fg` / `--warn-bg` / `--warn-border` | `#92400E` / `#FFFBEB` / `#FDE68A` | **6.84:1 (AA)** | `blocked`, `pending`, `setup_required`, manual locks |
| `--danger-fg` / `--danger-bg` / `--danger-border` | `#B42318` / `#FEF3F2` / `#FECDCA` | **6.05:1 (AA)** | `failed`, `rejected`, `cancelled`, `-` old diff |
| `--neutral-fg` / `--neutral-bg` / `--neutral-border` | `#334155` / `#F1F5F9` / `#CBD5E1` | **9.45:1 (AAA)** | Neutral tags, unstarted items (`open`), secondary badges |

---

## 3. Vietnamese Ergonomic Typography & Strict 4-Tier Scale (`RX-UI-03`, `RX-UI-14`)

- **Fonts (self-hosted via `next/font/google`):**
  - `--font-sans`: `'Be Vietnam Pro'`, tuned for stacked Vietnamese diacritics (`ế`, `ộ`, `ễ`, `ử`) at `12px–14px`.
  - `--font-mono`: `'JetBrains Mono'`, restricted strictly to UUIDs, `[char_start..char_end]`, version labels (`v1 -> v2`), status telemetry gates, and `tabular-nums` counters/dates.
- **Hard Floor & Scale:** **Zero `font-size < 12px`** anywhere in application CSS or components.
  1. **Tier XS (`12px` / `lh 1.45`):** Badges, timestamps, table column headers, source offsets, version numbers, nav group labels.
  2. **Tier SM (`14px` / `lh 1.55`):** All workspace body prose (`max-width: 68ch`), buttons, inputs, task titles, evidence blockquotes, sidebar links (sub-hierarchy via `400 / 500 / 600` weight and `--ink` vs `--ink-2` vs `--ink-3`).
  3. **Tier LG (`18px` / `lh 1.35` / `ls -0.015em`):** Section headings, drawer task titles, modal titles, card group titles.
  4. **Tier XL (`24px` / `lh 1.25` / `ls -0.025em`):** Page H1 headers and KPI metric counters (`tabular-nums`).
  - **Marketing Hero Exception:** `.lp-hero h1` and `.welcome-copy h1` scale cleanly via `clamp(30px, 4vw, 44px)`.

---

## 4. Shape Lock, Spacing & Anti-Slop Hard Gates

- **Radius Scale:** `4px` (badges, diffs, progress tracks) · `6px` (buttons, inputs, compact chips, nav links) · `8px` (cards, panels, Kanban rails, tables, evidence frames) · `12px` (modals, dialogs, toasts). Pill `999px` only for avatars, status dots, and explicit filter/clarification chips.
- **Hard Anti-Slop Gates:**
  1. **0** rules with `font-size < 12px` in CSS.
  2. **0** legacy lavender surface/border/text hexes.
  3. **0** ALL-CAPS tracked `.eyebrow` spam above workspace headings.
  4. **0** tilted mockup cards (`rotate(...)`) or pastel rounded-square icon tiles (`.metric-icon`).
  5. **0** repetitive `spark` icons signaling "AI magic".
  6. **0** nested "cards inside cards" for static metadata — use hairline dividers and flat `<dl>` tables.
  7. **0** horizontal scroll overflow (`scrollWidth <= innerWidth`) across desktop (`1440px`), tablet (`1000px`), and mobile (`375px` / `390px`).
