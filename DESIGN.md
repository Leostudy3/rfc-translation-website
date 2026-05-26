# RFC 中文翻译站 Design System

## 1. Visual Theme & Atmosphere

**Clean Scholar** — A quiet, library-like atmosphere that prioritizes reading comfort. Low visual noise, generous whitespace, and subtle warmth. The design recedes so the content speaks.

- Density: Comfortable / generous
- Mood: Focused, calm, trustworthy
- Inspiration: Linear (precision), Stripe (trust), rfc2cn (utility)

## 2. Color Palette & Roles

| Token | Hex | Role |
|-------|-----|------|
| `--bg` | `#f7f8fa` | Page background |
| `--surface` | `#ffffff` | Card / column surface |
| `--text` | `#1a1a2e` | Primary text |
| `--text-secondary` | `#6b7280` | Labels, metadata |
| `--border` | `#e5e7eb` | Column divider, subtle borders |
| `--accent` | `#2563eb` | Links, interactive elements |
| `--accent-bg` | `#eef2ff` | Section heading background |
| `--accent-text` | `#1e40af` | Section heading text |
| `--highlight` | `#f8f9fc` | Row hover |

## 3. Typography Rules

| Level | Size | Weight | Line Height | Font |
|-------|------|--------|-------------|------|
| Page title | 28px | 700 | 1.3 | System sans |
| Section heading | 15px | 700 | 1.5 | System sans |
| Body (English) | 13.5px | 400 | 1.8 | `"SF Mono", "Cascadia Code", Consolas, monospace` |
| Body (Chinese) | 14.5px | 400 | 1.9 | System sans |
| Metadata | 13px | 500 | 1.4 | System sans |
| Column header | 11px | 700 | 1 | System sans, uppercase |

## 4. Component Stylings

### Column Headers
- Background: transparent
- Text: `--text-secondary`, 11px, uppercase, 700 weight, 0.08em letter-spacing
- Bottom border: 2px solid `--accent`
- Padding: 12px 20px

### Section Heading Row
- Background: `--accent-bg` (#eef2ff)
- Text: `--accent-text`, 15px, 700 weight
- Padding: 14px 20px
- Border-top: 1px solid `--border`

### Paragraph Row
- Background: `--surface`
- Padding: 10px 20px
- Border-bottom: 1px solid #f1f3f5
- Hover: background `--highlight`

### Metadata Bar
- Background: transparent
- Border: none
- Bottom divider: 1px solid `--border`
- Label color: `--text-secondary`

## 5. Layout Principles

- **Max-width**: 1400px, centered
- **Two-column grid**: English | Chinese, equal flex
- **Column gap**: 0 (separated by 1px `--border`)
- **Whitespace**: Generous; 24px main padding, 20px column padding
- **Breathing room**: 24px between metadata and columns

## 6. Depth & Elevation

| Level | Shadow | Use |
|-------|--------|-----|
| Ground | None | Page background |
| Surface | `0 1px 3px rgba(0,0,0,0.04)` | Column container |

## 7. Borders & Radius

- Column container: 10px border-radius, 1px solid `--border`
- Internal column divider: 1px solid `--border`
- Section divider: 1px solid #e8eaed
- No border-radius on internal rows

## 8. Do's and Don'ts

**Do:**
- Keep the reading area as the clear focal point
- Use thin, minimal borders between rows
- Let whitespace separate sections more than lines
- Use color sparingly — only for interaction and hierarchy

**Don't:**
- Don't use heavy borders or dividers
- Don't add backgrounds to regular paragraph rows
- Don't use multiple accent colors
- Don't clutter with icons or decorative elements
- Don't use full-width separators between every row

## 9. Responsive Behavior

- **Desktop** (>1024px): Two-column side-by-side, max-height scrolling
- **Tablet** (768-1024px): Two-column, reduced padding
- **Mobile** (<768px): Single column, English above Chinese per paragraph
