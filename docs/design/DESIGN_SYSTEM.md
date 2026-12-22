# DataCenter IQ — Enterprise Design System (v1.4.0)

## 1. Visual Principles
- **Calm Engineering Precision:** Neutral deep-navy/charcoal surfaces with crisp 1px borders; no heavy drop shadows, neon glows, or decorative gradients.
- **High Signal-to-Noise:** Status colors (`green`, `amber`, `red`, `blue`) are reserved strictly for semantic meaning — never decorative noise.
- **Accessible & Fast:** `>= 4.5:1` text contrast targets across both Dark and Light themes, visible `:focus-visible` outlines, keyboard-first navigation, zero build step.

## 2. Color Tokens (`docs/assets/tokens.css`)

### Dark Theme (Default)
| Token | Value | Usage |
| --- | --- | --- |
| `--bg-canvas` | `#0B1120` | Application shell background |
| `--bg-surface` | `#111827` | Cards, panels, sidebar, top bar |
| `--bg-elevated` | `#161F33` | Nested blocks, table headers, modals |
| `--bg-input` | `#0D1526` | Form controls & search inputs |
| `--border-subtle` | `#1F2937` | Structural dividers & card outlines |
| `--border-strong` | `#334155` | Focus hover / active controls |
| `--text-primary` | `#F1F5F9` | Primary headings & data values |
| `--text-secondary` | `#CBD5E1` | Body prose & table cells |
| `--text-muted` | `#94A3B8` | Metadata, labels, captions |
| `--text-dim` | `#94A3B8` | WCAG AA-compliant secondary text (raised from `#64748B` in v1.4.0) |
| `--accent-primary` | `#2563EB` | Active controls, primary buttons |
| `--accent-cyan` | `#06B6D4` | Engineering flow lines, active links |
| `--status-ok` | `#10B981` | `VERIFIED`, `QUALIFIED`, `ELIGIBLE_FOR_HUMAN_APPROVAL` |
| `--status-warn` | `#F59E0B` | `CONDITIONAL`, `WARNING`, `SIMULATED`, `PLANNED` |
| `--status-danger` | `#EF4444` | `CRITICAL_BLOCK`, `FAILED`, `QUALITY_HOLD`, `DENIED` |

### Light Theme (`[data-theme="light"]`)
- `--bg-canvas: #F8FAFC`, `--bg-surface: #FFFFFF`, `--bg-elevated: #F1F5F9`, `--border-subtle: #E2E8F0`, `--text-primary: #0F172A`, `--text-secondary: #334155`, `--text-muted: #64748B`.
- Semantic accents preserve AA contrast (`--status-ok: #059669`, `--status-warn: #D97706`, `--status-danger: #DC2626`).

## 3. Typography
- **UI Sans:** `Inter`, `-apple-system`, `BlinkMacSystemFont`, `"Segoe UI"`, `sans-serif`
- **Engineering Mono:** `JetBrains Mono`, `ui-monospace`, `SFMono-Regular`, `Menlo`, `monospace` (IDs, equations, SHA-256 hashes, timestamps, numerical margins, gate codes).
- **Scale:** Page Title `18px/700`, Section Heading `14px/600`, Body `13px/400`, Table `12px/400`, Labels/Badges `10.5px/600` uppercase tracked `+0.04em`.

## 4. Spacing, Borders & Elevation
- Spacing rhythm: `4px` base unit (`8`, `12`, `16`, `20`, `24px`).
- Border radius: `6px` (inputs/chips), `8px` (buttons/badges/rows), `10px` (cards/modals).
- Elevation: flat `1px` borders for inline cards; subtle shadow only on modals, drawers, and spotlight tour overlays.

## 5. Iconography
- **Lucide Icons** (via CDN, `stroke-width: 1.75`, `15px–18px` sizing) across sidebar domains, KPI headers, toolbar actions, and status indicators.

## 6. Core Components
- **Collapsible Sidebar (`256px` / `64px` collapsed; slide-over drawer `< 1024px`)** organized into 10 enterprise domains.
- **Sticky Top Utility Bar (`56px`)** housing mobile drawer button, global search (`/`), 4-persona selector, Guided/Pro toggle, Dark/Light toggle, Copy Executive Summary, and `Built by Nikhil Bhoite` badge.
- **KPI Card:** Clickable button-card linking directly to the owning module.
- **Data Table:** Horizontal scroll wrapper, sticky header, search input, severity/status filter, clickable sort headers, explicit empty state.
- **Asset Detail View:** Consistent 10-tab layout across all physical & mechanical assets.
- **Confirmation Dialog & Toast:** Explicit human confirmation prior to submitting governance approvals/waivers.
- **Attribution Watermarks:** Subtle diagonal repeating viewport watermark, Digital Twin SVG watermark, Plotly bottom-right `layout.annotations` watermark, top-bar badge, and footer copyright.
