---
name: Adventure Editorial
colors:
  surface: '#fdf8f8'
  surface-dim: '#ddd9d8'
  surface-bright: '#fdf8f8'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f7f3f2'
  surface-container: '#f1edec'
  surface-container-high: '#ebe7e6'
  surface-container-highest: '#e5e2e1'
  on-surface: '#1c1b1b'
  on-surface-variant: '#444748'
  inverse-surface: '#313030'
  inverse-on-surface: '#f4f0ef'
  outline: '#747878'
  outline-variant: '#c4c7c7'
  surface-tint: '#5f5e5e'
  primary: '#000000'
  on-primary: '#ffffff'
  primary-container: '#1c1b1b'
  on-primary-container: '#858383'
  inverse-primary: '#c8c6c5'
  secondary: '#5e5e5b'
  on-secondary: '#ffffff'
  secondary-container: '#e1dfdb'
  on-secondary-container: '#63635f'
  tertiary: '#000000'
  on-tertiary: '#ffffff'
  tertiary-container: '#1c1b1a'
  on-tertiary-container: '#868382'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#e5e2e1'
  primary-fixed-dim: '#c8c6c5'
  on-primary-fixed: '#1c1b1b'
  on-primary-fixed-variant: '#474746'
  secondary-fixed: '#e4e2dd'
  secondary-fixed-dim: '#c8c6c2'
  on-secondary-fixed: '#1b1c19'
  on-secondary-fixed-variant: '#474744'
  tertiary-fixed: '#e6e2df'
  tertiary-fixed-dim: '#cac6c4'
  on-tertiary-fixed: '#1c1b1a'
  on-tertiary-fixed-variant: '#484645'
  background: '#fdf8f8'
  on-background: '#1c1b1b'
  surface-variant: '#e5e2e1'
  terracotta-alert: '#C84C32'
  sage-safe: '#4A6741'
  surface-white: '#FFFFFF'
  surface-carbon-overlay: '#222222'
typography:
  display-hero:
    fontFamily: Instrument Serif
    fontSize: 80px
    fontWeight: '400'
    lineHeight: '1.0'
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Instrument Serif
    fontSize: 48px
    fontWeight: '400'
    lineHeight: '1.1'
  headline-lg-mobile:
    fontFamily: Instrument Serif
    fontSize: 36px
    fontWeight: '400'
    lineHeight: '1.1'
  headline-md:
    fontFamily: Instrument Serif
    fontSize: 32px
    fontWeight: '400'
    lineHeight: '1.2'
  body-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '400'
    lineHeight: '1.6'
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: '1.6'
  label-caps:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '600'
    lineHeight: '1.0'
    letterSpacing: 0.1em
  mono-ui:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: '500'
    lineHeight: '1.4'
    letterSpacing: -0.01em
spacing:
  section-gap: 5rem
  gutter: 1.5rem
  margin-desktop: 4rem
  margin-mobile: 1.25rem
  stack-sm: 0.5rem
  stack-md: 1rem
  stack-lg: 2rem
---

## Brand & Style

This design system embodies the "Adventure Editorial" ethos—a high-end synthesis of a rigorous mathematical travel optimizer and the soulful storytelling of a luxury travel magazine. It is designed for the discerning traveler who values both logistical precision and aesthetic inspiration. 

The visual language follows a **Modern Minimalism** approach with **Brutalist** structural undertones. It rejects standard "app-like" tropes (rounded corners, soft gradients) in favor of high-contrast typography, sharp edges, and a "Linen and Carbon" color palette. The interface feels like a printed broadsheet: authoritative, tactile, and expansive. 

The emotional response should be one of "Informed Wanderlust"—where the user feels the excitement of discovery backed by the confidence of an expert AI agent. Use generous white space to allow immersive, high-grain photography to serve as the primary window into the destination.

## Colors

The palette is anchored by the organic warmth of **Linen (#F9F7F2)**, which serves as the canvas for all views. This off-white base reduces eye strain compared to pure white while maintaining an "analog" paper feel.

- **Primary (Carbon):** Used for all structural elements, borders, and body text. It provides the high-contrast "ink" that defines the editorial look.
- **Secondary (Linen):** The fundamental background color.
- **Terracotta Alert:** A muted, earthy red used sparingly for budget warnings, high-crowd indicators, and critical errors.
- **Sage Safe:** A desaturated green used to signal low crowds, high AI confidence, and "optimized" routes.
- **Surface White:** Reserved exclusively for high-priority cards or menus that need to physically lift off the linen background.

## Typography

The typographic hierarchy relies on a high-contrast pairing:

- **Instrument Serif** is the voice of the destination. Use it for hero titles, day markers (e.g., "Day 01"), and emotional headers. It should feel elegant, slightly condensed, and authoritative.
- **Inter** is the voice of the engine. It handles all utility, logistics, data points, and body copy. 

For editorial impact, use `label-caps` for small metadata (like "ESTIMATED BUDGET" or "CONFIDENCE SCORE") to create a structured, journalistic grid feel. Ensure line heights for body text remain generous to preserve the "breathable" quality of the layout.

## Layout & Spacing

This design system utilizes a **12-column Fluid Grid** for desktop and a **4-column Fluid Grid** for mobile. 

- **The Editorial Stack:** Vertical rhythm is prioritized. Use `section-gap` (80px) to separate major itinerary phases or different geographic regions.
- **Masonry Grids:** Itineraries and destination galleries use an asymmetric masonry layout. Cards should vary in height based on image aspect ratio (3:4, 4:5, or 1:1) to mimic a scrapbook or high-end magazine layout.
- **Whitespace:** Never crowd the edges. On desktop, a minimum margin of 64px (`margin-desktop`) is required to keep the content centered and prestigious.

## Elevation & Depth

Depth is achieved through **Tonal Layers** and **Low-Contrast Outlines** rather than traditional shadows.

1.  **The Base:** Linen (#F9F7F2).
2.  **Surface Tier:** Cards use Pure White (#FFFFFF) with a razor-thin 1px Carbon (#1A1A1A) border at low opacity (10-15%). 
3.  **The Overlay:** For navigation or the "Skeptic Sidebar," use Carbon (#222222) with 90% opacity to create a high-contrast "Night Mode" layer over the linen.
4.  **Interaction Depth:** Only upon hover should a card lift. Use a "Flat Lift" effect: a subtle 1.02x scale and a slightly more defined, non-diffused 4px shadow to mimic a physical photograph being picked up.

## Shapes

The shape language is strictly **Sharp (0px radius)**. 

Every UI element—from buttons and input fields to destination images and entity chips—must maintain 90-degree corners. This reinforces the "print-on-paper" aesthetic and differentiates the product from typical rounded, "bubble-like" mobile apps. Borders should be used to define structure, typically 1px in width.

## Components

- **Large Text Inputs:** The primary interface for AI interaction. These should be full-width, border-bottom only, using `headline-md` for the input text. No placeholder icons; use simple serif labels.
- **Entity Chips:** Representing destinations, dates, or tags. These are sharp-edged boxes with a 1px border. When an entity is being "extracted" from text, use a 1px pulsing border transition.
- **Progressive Loading Skeletons:** Instead of spinning wheels, use a Linen-to-White shimmering gradient on sharp-edged blocks. While data "streams," the block's border should pulse subtly in Carbon.
- **The "Skeptic" Sidebar:** A high-contrast (Carbon background) drawer that slides in from the right. It uses `mono-ui` typography to provide transparency on AI sources and data logic.
- **Progressive Cards:** Destination cards that, on hover, transition from a high-grain static photograph to a muted 2-3 second looping video, mimicking a living magazine.
- **Buttons:** Primary buttons are solid Carbon with Linen text. Secondary buttons are outlined Carbon with no fill. All are sharp-edged and use `label-caps`.