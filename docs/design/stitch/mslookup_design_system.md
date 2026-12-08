---
name: "MSLookup Enterprise Conferência"
description: "High-density, keyboard-friendly light-mode design system for MSLookup's Anvisa regulatory verification workspace."
---

## Overview

MSLookup is a corporate web workspace used by pharmaceutical and hospital supply bidding specialists to locate, verify, and record Anvisa sanitary registration numbers. The interface prioritizes visual clarity, balanced information density, fast keyboard and mouse navigation, and zero wasted horizontal or vertical space.

The visual direction is **Corporate / Modern Minimalism** inspired by high-productivity document review and data processing tools: crisp white work surfaces over cool-tinted neutral grounds, clear typographic hierarchy with tabular numerals for registration codes, subtle hairline borders instead of heavy shadows, and semantic status indicators used strictly for regulatory and workflow states.

## Colors

The palette uses an authoritative clinical cobalt primary (`#0037B0` / `#1D4ED8`) paired with cool-neutral slate surfaces (`#FAF8FF` ground, `#FFFFFF` active cards) so long verification sessions remain calm and legible. Semantic status colors (`success`, `warning`, `error`) are reserved exclusively for sanitary status, match alerts, and workflow states—never for decoration.

```yaml
colors:
  primary: "#0037B0"
  on-primary: "#FFFFFF"
  primary-container: "#1D4ED8"
  on-primary-container: "#FFFFFF"
  primary-soft: "#EFEFFF"
  on-primary-soft: "#002682"
  secondary: "#4D5B94"
  on-secondary: "#FFFFFF"
  secondary-container: "#DCE1FF"
  on-secondary-container: "#1D2C63"
  surface: "#FAF8FF"
  surface-container-lowest: "#FFFFFF"
  surface-container-low: "#F3F2FE"
  surface-container: "#EDEDF9"
  surface-container-high: "#E8E7F3"
  on-surface: "#1A1B23"
  on-surface-variant: "#434655"
  outline: "#747686"
  outline-variant: "#C4C5D7"
  success: "#15803D"
  on-success: "#FFFFFF"
  success-container: "#DCFCE7"
  on-success-container: "#14532D"
  warning: "#B45309"
  on-warning: "#FFFFFF"
  warning-container: "#FEF3C7"
  on-warning-container: "#78350F"
  error: "#BA1A1A"
  on-error: "#FFFFFF"
  error-container: "#FFDAD6"
  on-error-container: "#93000A"
```

## Typography

**Schibsted Grotesk** leads section headers, product titles, and candidate names with crisp geometric clarity. **Commissioner** handles all operational labels, metadata, and natural-language match explanations. **Source Code Pro** renders Anvisa registration numbers, presentation codes, and quantities with unambiguous character distinction and `tabular-nums`.

```yaml
typography:
  headline-lg:
    fontFamily: "Schibsted Grotesk"
    fontSize: 22px
    fontWeight: 700
    lineHeight: 28px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Schibsted Grotesk"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: -0.15px
  title-md:
    fontFamily: "Schibsted Grotesk"
    fontSize: 15px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-md:
    fontFamily: "Commissioner"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Commissioner"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Commissioner"
    fontSize: 13px
    fontWeight: 600
    lineHeight: 18px
    letterSpacing: 0px
  label-sm:
    fontFamily: "Commissioner"
    fontSize: 11px
    fontWeight: 600
    lineHeight: 14px
    letterSpacing: 0.2px
  mono-md:
    fontFamily: "Source Code Pro"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

The workspace is optimized for **1366×768** and **1920×1080** desktop viewports using a full-bleed fluid shell: a compact 52px top header, a collapsible 280px left item-queue sidebar, and a fluid main verification pane that uses the full remaining width. A strict 4px/8px spacing scale keeps rows tight and scannable without cramping.

```yaml
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 24px
  2xl: 32px
```

## Elevation & Depth

Hierarchy relies on tonal surface stepping (`surface` ground `#FAF8FF`, `surface-container-low` `#F3F2FE` for sidebars and secondary bands, `surface-container-lowest` `#FFFFFF` for primary work cards) paired with crisp 1px `outline-variant` borders. Drop shadows are avoided on standard cards; only sticky bars or floating overlays use subtle elevation.

## Shapes

Sharp, disciplined corners reinforce enterprise precision. Action buttons, inputs, and status badges use compact radii (`6px` / `4px`), while primary workspace containers and candidate cards use `8px`–`12px`.

```yaml
rounded:
  sm: 4px
  DEFAULT: 6px
  md: 8px
  lg: 12px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are immediate and functional: 100ms ease-out for hover, focus, and selection confirmation; 180ms cubic-bezier for collapsible sidebar and candidate detail expansion. No decorative loops or layout-thrashing animations.

```yaml
motion:
  state-change:
    duration: 100ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 180ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

All interface copy is written in clear, direct **Brazilian Portuguese** tailored to bidding and regulatory operators—never developer jargon, enums, or variable names.

- **Tone:** Objective, calm, operational.
- **Capitalisation:** Sentence case for headings, labels, and buttons (`Selecionar registro`, `Consultar na Anvisa`, `Exportar planilha Excel`).
- **Actions:** Verb-first labels that distinguish saving a decision (`Selecionar registro`) from copying (`Copiar registro`) and external lookup (`Consultar na Anvisa`).
- **Safety:** Never present technical match scoring as official sanitary confirmation; always keep critical alerts visible even when a card is collapsed.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
