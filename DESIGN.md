---
name: Ascend OS
description: A job-search instrument. The agent's evidence, read in black and white.
colors:
  ink: "#000000"
  paper: "#ffffff"
typography:
  label:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "11px"
    fontWeight: 400
    letterSpacing: "0.08em"
  data:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.45
  title:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "20px"
    fontWeight: 600
    lineHeight: 1.2
  figure:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "48px"
    fontWeight: 600
    lineHeight: 1
rounded:
  none: "0px"
spacing:
  gutter-mobile: "16px"
  gutter-desktop: "24px"
  row: "8px"
components:
  button-primary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "6px 12px"
  button-outline:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.none}"
    padding: "4px 12px"
  button-outline-hover:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
  row-hover:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
  header-open-job:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
---

# Design System: Ascend OS

## Overview

**Creative North Star: "Datamatics Field"**

Ascend OS reads like a calibrated instrument printing to a black field. Every job is a specimen, identified by an accession number (J-0004) and measured by readings: profile fit, resume grade, market salary and the consider score. The screen shows those readings and the evidence behind them, nothing decorative. There are exactly two values, pure black and pure white. Nothing sits between them: no grey, no tint, no colour, no opacity.

With no colour to use, state is carried by form. A mark can be filled, hollow, struck through, dashed or inverted. A number's importance comes from weight, case and inversion, not from size. The data stays at two type sizes, and a larger size appears only for the open job's name and its consider score. The layout is dense and ruled with hairlines: on desktop, a dozen jobs or more fit on one screen without scrolling.

**Key Characteristics:**
- Two values only: #000 field, #fff marks. Hover, selection and the open job invert.
- One monospace family (Geist Mono) with tabular, slashed-zero figures everywhere.
- Hairline bar-meters for scores, a barcode per agent run (one bar per step), and a tick scale for sourced salary figures.
- Every artifact is numbered: accession J-nnnn, run n, resume vn.
- Motion is limited to two signals: a crawling dashed underline for live work, and a single-frame negative flash when a run ends.

## Colors

The palette is a strict black-and-white pair. Tones are not a range to choose from.

### Neutral
- **Field Black** (#000000): the page, every row at rest, and the text inside inverted blocks.
- **Mark White** (#ffffff): text, hairline rules, meter bars, and the fill of an inverted block (the open job's header, the active tab or filter, the primary button).

### Named Rules
**The No-Grey Rule.** Never use opacity, `/70`-style alpha, grey hex, or anti-aliased sub-pixel bars to suggest a secondary value. To de-emphasise, use the 11px caps label, a dashed or struck form, or remove the element.

**The One Inversion Rule.** Swapping ink and paper is the only highlight. It marks the thing that is open, hovered, selected or primary, and nothing else.

## Typography

**Display, body and label font:** Geist Mono (fallback ui-monospace, monospace)

**Character:** a single, quiet face that reads as instrument output. Tabular figures keep columns of scores aligned.

### Hierarchy
- **Figure** (600, 48px, 1.0): only the open job's consider score.
- **Title** (600, 20px, 1.2): only the open job's company name.
- **Data** (400 or 600, 13px, 1.45): every value, name and sentence. Summaries may go to 15px for reading, capped at 68ch.
- **Label** (400, 11px, +0.08em, uppercase): column heads, units, grader names, tags and flags.

### Named Rules
**The Two-Sizes Rule.** Data and label are the only working sizes. Rank comes from weight (600), case (caps label) and inversion, never from a new font size.

## Layout

The board is one full-width ruled table, ranked by consider score. Columns drop out by breakpoint so the essentials survive on a narrow screen:
- **Always:** rank, company/role, consider.
- **From sm (640px):** accession and the last run's barcode.
- **From md:** status.
- **From lg:** readings (bar-meters).
- **From xl:** market salary.

Below md, the status mark moves under the role. Gutters are 16px on mobile and 24px from sm. Rows are 8px apart, separated by 1px rules.

The job page has an inverted header (name, location, source link, the consider figure, then a status bar), a tab strip, and a body that splits into two columns from xl. Prose is capped at 68ch. While a run drawer is open, the page reserves 560px on the right.

## Elevation & Depth

Fully flat. There are no shadows, blur or layering effects. Depth is shown by inversion (a white block on black) and by 1px rules. The run drawer is a ruled panel fixed to the right edge, not a modal, and there is no scrim behind it.

## Shapes

Square corners everywhere (0px radius). Borders are 1px solid in currentColor; dashed lines appear only for pending or provisional states. Status marks are drawn as 12px SVG glyphs:
- hollow square: drafted
- dashed square: processing
- slashed square: needs review
- filled square: applied
- filled square with extra bars: assessment, interview, offer
- struck square: rejected
- cross: failed

## Components

- **Bar-meter:** 1px bars on a fixed pitch, tall when on and short ticks when off. The profile ceiling is drawn as a double hairline. A Meter always sits next to its number; it never replaces it.
- **Run barcode:** one bar per agent step, with width and height encoding the step type (thought, call, result, refused or failed, final, error). While a run is live it is underlined with the dashed crawl.
- **Salary scale:** a 300px baseline with one bar per sourced figure. The median is a double hairline.
- **Capacity gauge:** 50px of ticks showing how much of the one resume page is filled.
- **Buttons:** the primary button is inverted (white with black text). Secondary buttons are 1px outline and invert on hover. A disabled button goes hollow and struck through, never greyed.
- **Tabs and filters:** caps labels; the active one is inverted.
- **Inputs:** a 1px currentColor border or underline on the field colour. Placeholders are italic, not dimmer.
- **Run drawer:** 560px, fixed right, closed with Esc. Steps are numbered rows; it flashes once (frame-invert) when the run ends.

## Do's and Don'ts

- **Do** show the evidence (the quote, the source domain, the grader name) next to every number.
- **Do** keep status readable without colour or a legend.
- **Don't** introduce a third value, an accent hue, rounded corners, shadows or card tiles.
- **Don't** scale an SVG mark down so that its 1px bars antialias into grey; resize by changing the bar count or pitch instead.
- **Don't** add icons where a word or a mark glyph already says it.
