# Accessibility Compliance Checklist (`ACCESSIBILITY.md`)

PlacementPilot is built to meet **WCAG 2.1 Level AA** guidelines across both Light and Dark themes and mobile viewports down to `320px`.

## Checklist of Implemented Controls

- **Semantic HTML5 Landmarks**: Uses `<header>`, `<nav aria-label="...">`, `<aside>`, `<main id="main-content">`, `<section aria-labelledby="...">`, and `<footer>` across `app/templates/base.html` and child views.
- **Skip-to-Content Link**: First focusable element on every page (`<a href="#main-content" class="skip-link">Skip to main content</a>`).
- **Heading Hierarchy**: Every page has a single `<h1>` followed sequentially by `<h2>` and `<h3>` section headings without skipped levels.
- **Explicit Input Labels**: Every `<input>`, `<select>`, and `<textarea>` is bound to a visible `<label for="...">` or `.sr-only` label for icon-less table controls.
- **Visible Focus Indicators**: Global `:focus-visible` outline (`2px solid var(--focus-ring)` with `2px` offset) preserved across buttons, links, inputs, and quiz options.
- **Keyboard Operability & Touch Targets**: All interactive buttons and links maintain a minimum `44px` height, mobile drawer closes cleanly on `Escape`, and quiz options are native `<button>` elements.
- **Color Contrast >= 4.5:1**: Curated slate/cobalt light and dark palettes ensure high-contrast foreground text on both canvas and structural surfaces.
- **No Color-Only State Signaling**: Readiness statuses, skill gaps, quiz feedback, and at-risk flags always pair color with explicit text labels (`Met`, `Gap: 2 lvls`, `At Risk`, `Correct`, `Incorrect`).
- **Accessible Chart Alternatives**: Every Chart.js `<canvas>` has `role="img"`, an `aria-label` description, and an expandable `<details>` HTML `<table>` containing the exact underlying dataset.
- **Live Regions for Dynamic Feedback**: Auth errors, skill updates, AI/rule coaching, study plan updates, and adaptive quiz explanations use `role="alert"` / `aria-live="polite"`.
- **Reduced Motion Support**: `@media (prefers-reduced-motion: reduce)` disables non-essential transitions and animations in `app/static/css/styles.css`.
- **Responsive Design (>= 320px)**: Fluid CSS grid breakpoints stack KPI cards, 2-column layouts, and sidebar navigation cleanly down to `320px` without horizontal page overflow.
