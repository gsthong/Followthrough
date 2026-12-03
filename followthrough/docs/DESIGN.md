# FOLLOWTHROUGH Design System — Vibrant Tactile Hybrid Workspace

> **Architecture & Aesthetic Thesis:** Inspired by modern high-craft 2025/2026 productivity workspaces (**Amie, Superlist, Folk, Clay, Mercury/Ramp, Linear**), combining a grounded **Deep Obsidian Left Navigation Rail (`#0F172A`)** with a **Sunlit Neutral Light Workspace (`#F6F7F9`)**, **Flat 2.0 Tactile Cards**, and a purposeful **Multi-Chromatic Semantic Palette** (**Precision Cobalt `#1D4ED8`**, **Persimmon Coral `#EA580C`/`#C2410C`**, **Emerald `#047857`**, **Deep Teal `#0F766E`**, **Archival Amber `#D97706`**). Built without AI-slop templates, with `0` rules `< 12px`, `0` lavender wash, and `100%` WCAG 2.1 AA+ verified contrast.

---

## 1. Hybrid Polarity & Tactile Surfaces

1. **Dark Anchor Rail + Bright Sunlit Workspace:**
   - **Left Rail (`.sidebar`, `236px`):** Deep Obsidian `#0F172A` with crisp `#CBD5E1` / `#FFFFFF` links, multi-tone 3-bar `-13deg` signature mark (Cobalt `#3B82F6` + Teal `#14B8A6` + Coral `#F97316`), active Cobalt `#3B82F6` left indicator, and Coral (`#C2410C`) pending inbox counter.
   - **Workspace Canvas (`#F6F7F9`):** High-legibility sunlit neutral with crisp `#FFFFFF` tactile cards carrying layered Flat 2.0 shadows (`--shadow-card`, hover lift `-2px` + `--shadow-card-hover`).
2. **Vibrant Tactile Differentiation (Anti-Monochrome):**
   - **Today (`/`):** Color-coded KPI top accents (`Cobalt`, `Amber`, `Coral`, `Emerald`), subtle sky-to-teal brief banner gradient, ambient-lit Obsidian capture spotlight (`#0F172A` + Cobalt/Coral glows).
   - **Assistant (`/assistant`):** 4 color-coded prompt cards, tricolor top editorial bar on query composer, and high-contrast Obsidian editorial principles card on the right aside.
   - **Tasks (`/tasks`):** Distinct color-tinted Kanban column rails (`Slate`, `Cobalt Blue`, `Amber`, `Emerald`), 3px status-colored card borders, deterministic multi-color teammate avatars (`tone-0..tone-4`).
   - **Inbox AI (`/inbox`):** Color-coded 4px left operation bars (`Create` Emerald, `Complete` Teal, `Clarify` Coral, `Update` Cobalt), GitHub red/green field diff pills, amber archival quote blockquotes.
   - **Workflow (`/workflow`):** Progressive 6-step pipeline accent borders and vibrant Coral (`#EA580C`) dependency arrows over a dotted technical SVG canvas.
   - **Landing (`/gioi-thieu`):** Soft radial sunlit hero glows (Cobalt sky `#DBEAFE` + Apricot `#FFEDD5` — zero purple SaaS haze), Obsidian card header banner with 5 color-coded milestone dots, and rich Obsidian ambient closing band.

---

## 2. Verified Multi-Chromatic WCAG 2.1 AA+ Palette

| Semantic Role | Foreground / Accent | Background / Tint | Contrast Ratio | Usage |
| --- | --- | --- | --- | --- |
| Primary Cobalt | `#1D4ED8` / `#FFFFFF` on Cobalt | `#EFF6FF` (`#1D4ED8` on `#EFF6FF`) | **6.70:1** / **6.16:1 (AA+)** | Primary CTAs, active flows, in-progress states |
| Persimmon Coral | `#C2410C` / `#FFFFFF` on Coral | `#FFF7ED` | **4.88:1** / **5.18:1 (AA)** | Pending Inbox count, urgent drift warnings, spotlights |
| Emerald | `#047857` | `#ECFDF5` | **5.21:1 (AA)** | Completed tasks, SSE live badge, `+` new field diff |
| Deep Teal | `#0F766E` | `#F0FDFA` | **5.25:1 (AA)** | AI config badge, OCR/Audio tools, verified notes |
| Archival Amber | `#92400E` / `#111827` on `#FEF3C7` | `#FFFBEB` / `#FEF3C7` | **6.84:1** / **15.93:1 (AAA)** | Verbatim quote highlights, waiting status, manual locks |
| Crimson | `#B91C1C` | `#FEF2F2` | **5.91:1 (AA)** | Errors, conflicts, `-` removed field diff |
| Obsidian Rail | `#F8FAFC` / `#CBD5E1` | `#0F172A` / `#1E293B` | **17.06:1** / **12.02:1 (AAA)** | Sidebar rail, focal cards, `TaskDetail` header |

---

## 3. Strict 4-Tier Vietnamese Type Scale & Anti-Slop Gates

- **`Be Vietnam Pro`** (`--font-sans`) + **`JetBrains Mono`** (`--font-mono`, `tabular-nums` for IDs, versions, dates, KPIs).
- **4 tiers (`12px` / `14px` / `18px` / `24px`, plus landing hero `clamp(32px, 4vw, 44px)`):** **0** CSS declarations `< 12px`, **0** legacy lavender hexes, **0** ALL-CAPS `.eyebrow` spam, **0** `spark` icons, **0** tilted card gimmicks.
