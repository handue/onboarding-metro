---
name: Onboarding Metro
description: A wall-mounted transit diagram in daylight, where a new hire's onboarding route is the whole interface.
colors:
  line-tools: "#2457D6"
  line-people: "#C2480A"
  line-policies: "#0B7D6E"
  ink: "#241C14"
  ink-secondary: "#5A4D40"
  ground-butter: "#FFF0C4"
  board-cream: "#FFFCF3"
  track-tan: "#EBDDB0"
  rule-tan: "#D9C791"
  sun-current: "#FFC21F"
  paper-white: "#FFFFFF"
  ink-hover: "#43362A"
  ink-on-dark: "#FFF4D6"
  hover-cream: "#FFF4D6"
  todo-stroke: "#C9B676"
  disabled-fill: "#E7DBB8"
  disabled-text: "#5E5240"
  muted-border: "#B8A670"
  disabled-checked: "#6E6150"
  disabled-box: "#F6EED6"
typography:
  display:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "36px"
    fontWeight: 800
    lineHeight: 1.04
    letterSpacing: "-0.02em"
  display-compact:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "30px"
    fontWeight: 800
    lineHeight: 1.04
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "0em"
  lede:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0em"
  label:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "0em"
  caption:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "0em"
  micro:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 800
    lineHeight: 1.4
    letterSpacing: "0em"
  button:
    fontFamily: "Bricolage Grotesque, Avenir Next, Segoe UI, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "0em"
rounded:
  xs: "6px"
  sm: "8px"
  lg: "14px"
  xl: "18px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  header-h: "76px"
  dock-w: "440px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ink-on-dark}"
    typography: "{typography.button}"
    rounded: "{rounded.lg}"
    padding: "0 22px"
    height: "52px"
  button-primary-hover:
    backgroundColor: "{colors.ink-hover}"
  button-primary-disabled:
    backgroundColor: "{colors.disabled-fill}"
    textColor: "{colors.disabled-text}"
  button-secondary:
    backgroundColor: "{colors.board-cream}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "0 22px"
    height: "52px"
  button-secondary-hover:
    backgroundColor: "{colors.hover-cream}"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "0 18px"
    height: "44px"
  button-quiet-hover:
    backgroundColor: "{colors.board-cream}"
  panel:
    backgroundColor: "{colors.board-cream}"
    textColor: "{colors.ink}"
    rounded: "{rounded.xl}"
    padding: "30px"
  map-board:
    backgroundColor: "{colors.board-cream}"
    rounded: "{rounded.xl}"
    padding: "20px 24px"
  map-key:
    backgroundColor: "{colors.board-cream}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "12px 16px"
  station-todo:
    backgroundColor: "{colors.paper-white}"
    size: "24px"
  station-done:
    backgroundColor: "{colors.line-tools}"
    textColor: "{colors.paper-white}"
    size: "24px"
  station-current:
    backgroundColor: "{colors.sun-current}"
    size: "34px"
  station-interchange:
    backgroundColor: "{colors.paper-white}"
    size: "34px"
  chip-line:
    backgroundColor: "{colors.line-tools}"
    textColor: "{colors.paper-white}"
    rounded: "{rounded.pill}"
    padding: "3px 12px"
  badge-current:
    backgroundColor: "{colors.sun-current}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "2px 11px"
  badge-done:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.board-cream}"
    rounded: "{rounded.pill}"
    padding: "2px 11px"
  badge-todo:
    textColor: "{colors.ink-secondary}"
    rounded: "{rounded.pill}"
    padding: "2px 11px"
  task-checkbox:
    backgroundColor: "{colors.paper-white}"
    rounded: "{rounded.sm}"
    size: "28px"
  task-checkbox-checked:
    backgroundColor: "{colors.ink}"
  progress-bar:
    backgroundColor: "{colors.track-tan}"
    rounded: "{rounded.pill}"
    height: "12px"
  progress-bar-lg:
    backgroundColor: "{colors.track-tan}"
    rounded: "{rounded.pill}"
    height: "18px"
  progress-fill:
    backgroundColor: "{colors.ink}"
    rounded: "{rounded.pill}"
  doc-row:
    textColor: "{colors.ink}"
    padding: "12px 2px"
  line-tag:
    backgroundColor: "{colors.line-people}"
    textColor: "{colors.paper-white}"
    typography: "{typography.micro}"
    rounded: "{rounded.pill}"
    padding: "2px 12px"
  train:
    backgroundColor: "{colors.ink}"
    rounded: "9px"
    width: "36px"
    height: "22px"
---

# Design System: Onboarding Metro

## Overview

**Creative North Star: "The Wall Diagram in Daylight"**

Onboarding Metro looks like a transit map screwed to a wall in a bright hall: a butter-warm ground, a white framed map board, near-black ink, and three bold lines with stations on them. The route map is the whole interface. The right-hand column is a station timetable board that explains whichever screen is current (upload list, processing steps, station detail). There are no stat cards, no tables, no sidebar navigation.

The tone is bright, warm, and legible at a glance. Everything is drawn with confident 2px ink outlines and flat fills; geometry is 45 and 90 degree bends with rounded corners, round dots, and pill labels. Bricolage Grotesque carries every word at heavy weights, so the system reads like signage, not like software chrome. Motion is a transit behavior (lines draw, a train rides, the current station pulses) and always explains progress.

The system rejects the generic HR/SaaS dashboard, purple gradients, emoji, stock illustration, and decorative glassmorphism (PRODUCT.md brand commitments).

**Key Characteristics:**
- Three fixed line colors carry meaning (Tools, People, Policies); no other hue is allowed to compete with them.
- One sun-yellow object on the map at a time: the "you are here" station.
- Ink-outlined, flat, daylight surfaces; depth is a soft warm shadow, never a hard offset.
- A single type family at weights 600 to 800; hierarchy comes from size and weight, not from a second face.
- Every state is shown by shape and fill, never by color alone (check mark, ring, pulse, label chip).

## Colors

A butter-and-cream daylight palette tinted warm throughout, with three saturated line colors and one yellow reserved for "current".

### Primary (the lines; binding brand colors)
- **Tools Blue** (#2457D6, `line-tools`): the Tools line, its stations, its chip and key swatch, and the Parse documents stage.
- **People Rust** (#C2480A, `line-people`): the People line and everything attached to it, plus the Extract tasks stage.
- **Policies Teal** (#0B7D6E, `line-policies`): the Policies line and everything attached to it, plus the Build map stage.

### Secondary
- **Sun Yellow** (#FFC21F, `sun-current`): the "you are here" station fill, the Current badge and "here" tag, the done-step number in the header, the active processing dot, the train windows, text selection, and the focused-label highlight. It marks current position and nothing else.

### Neutral
- **Ink** (#241C14, `ink`): all primary text, 2px outlines, the primary button, progress fill, train body, checked checkboxes, and done badges.
- **Ink Secondary** (#5A4D40, `ink-secondary`): secondary text, about 7:1 on the board.
- **Butter Ground** (#FFF0C4, `ground-butter`): the page background.
- **Board Cream** (#FFFCF3, `board-cream`): framed surfaces (map board, dock panel, key, secondary button, station labels).
- **Paper White** (#FFFFFF, `paper-white`): station dot centers, unchecked checkboxes, interchange dot centers, icon fills.
- **Track Tan** (#EBDDB0, `track-tan`): progress tracks and inactive connector bars.
- **Rule Tan** (#D9C791, `rule-tan`): hairline dividers and quiet borders (task rows, document rows, key border, stepper connectors).
- **Ghost Tan** (#C9B676, `todo-stroke`): the dotted ghost route, inactive stage dots, scrollbar thumb, disabled primary border.
- **Supporting neutrals:** `ink-hover` #43362A (primary hover), `ink-on-dark` #FFF4D6 (primary button text), `hover-cream` #FFF4D6 (secondary hover), `disabled-fill` #E7DBB8, `disabled-text` #5E5240, `muted-border` #B8A670 (to-do badge and disabled checkbox border), `disabled-checked` #6E6150, `disabled-box` #F6EED6.

### Named Rules
**The Line Colors Are Law Rule.** Tools #2457D6, People #C2480A and Policies #0B7D6E are the only chromatic hues on the page besides the sun yellow. They always appear together with a text name (chip, key, label), never as the only signal.

**The One Sun Rule.** Sun yellow (#FFC21F) marks the single current station and its direct echoes (badge, "here" tag, active stage). It is never used for decoration, hover, or a second concurrent focus.

**The Warm Neutral Rule.** Every neutral is warm-tinted. No pure gray, no pure black (#000), and no pure white page; white is reserved for dot centers, checkbox fields and text on line-colored pills.

## Typography

**Display Font:** Bricolage Grotesque (variable, weight 200-800, width 75-100%, self-hosted woff2 in `assets/fonts/`, latin and latin-ext subsets; fallback "Avenir Next", "Segoe UI", system-ui, sans-serif)
**Body Font:** Bricolage Grotesque (same family)
**Label/Mono Font:** none; tabular numerals (`font-variant-numeric: tabular-nums`) on counts, percentages, and page numbers.

**Character:** A friendly, slightly quirky grotesque at heavy weights, like station signage. Optical sizing is on (`font-optical-sizing: auto`). One family does everything.

### Hierarchy
- **Display** (800, 36px, 1.04, -0.02em): screen titles in the dock ("Turn your onboarding PDFs into a route.") and the station name in the panel. Drops to 30px at 900px wide and below. Balanced wrapping.
- **Title** (800, 20px, 1.2): processing stage names. The wordmark uses 20px / 800 / -0.01em.
- **Body** (600, 17px, 1.35): task labels. Lede paragraphs are 17px / 400 / 1.5 in Ink Secondary, capped at 36ch (56ch below 1180px).
- **Label** (700-800, 15px): section list titles, station map labels (700, 15px, 1.2; 14px at 900px and below, with the "here" tag staying 12px), stepper items, proc progress text, the "Next stop" line.
- **Caption** (600, 14px): panel meta, document titles and page counts, source lines (13.5px), hints (14.5px), map key.
- **Micro** (800, 13px): line chips, line-name tags on the map (0.01em tracking), and state badges; the "here" tag is 12px / 800.
- **Button text** (700, 17px; quiet button 15px).

### Named Rules
**The One Family Rule.** Bricolage Grotesque everywhere, with no second display or mono face. Contrast comes from weight (400 for lede, 600 body, 700-800 for anything you scan).

**The Tabular Numbers Rule.** Anything that counts or changes (progress, "N of 17 stations", match percentages, page numbers) uses tabular numerals so it does not jitter.

## Layout

A two-column stage on a 1560px max-width container, centered: the map board takes the flexible left column and the dock is a fixed 440px column, with a 28px gap and 28px/32px outer padding. Both columns are sticky at top 20px so the map and the primary action stay in view. The header is a 3-column grid (wordmark, stepper or overall-progress, Start over), minimum 76px, with a 2px ink bottom border.

The map canvas keeps a fixed 1000 x 680 coordinate system (aspect-ratio 1000/680) with an SVG route layer and absolutely positioned 44px station hit targets. Three line-name tags (Tools, People, Policies) are printed on the diagram at fixed coordinates, so line identity is a word on the map as well as a color. The map key sits inside the board at its bottom-right and uses a four-row, column-flowing grid; on the upload and processing screens only the three line rows show (a three-row grid), because no stations exist yet.

Spacing rhythm is a loose 4/8/12/16/24/32 scale (4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 30, 32 all appear); panel padding is 30px, task rows 14px vertical, document rows 12px vertical with 2px sides (hairline-divided, no box).

Breakpoints:
- **1180px:** single column; dock and board become static (not sticky); header padding 24px; lede max 56ch; task and doc lists cap at 680px.
- **900px:** header wraps (stepper or progress drops to its own row); display text 30px; station labels 14px (the "here" tag stays 12px); the map key moves below the canvas. When the layout is stacked, selecting a station or finishing one scrolls the panel (or the map, after a completion) into view, and focus moves to the panel title.
- **560px:** tighter stage and dock padding; the stepper shows only the active step's name.

Primary actions sit at the bottom of the dock column; the layout never introduces a sidebar nav.

## Elevation & Depth

Mostly flat and outlined. Depth comes from 2px ink outlines, cream-on-butter tonal layering, and one soft, warm ambient shadow under the framed surfaces. There are no hard offset shadows and no blur-glass.

### Shadow Vocabulary
- **Board ambient** (`box-shadow: 0 18px 32px -24px rgba(80, 56, 0, 0.45)`): the map board and dock panel, so they sit on the wall.
- **Primary lift** (`box-shadow: 0 8px 16px -8px rgba(36, 28, 20, 0.55)`): the primary button only; removed when disabled.
- **Train halo** (`box-shadow: 0 0 0 3px #FFFCF3, 0 6px 10px -2px rgba(36, 28, 20, 0.45)`): the train, a cream ring plus soft drop so it lifts off any line.
- **Focus halo** (`0 0 0 4px board-cream, 0 0 0 7px ink`): keyboard focus on a station dot.

### Named Rules
**The Outline-Not-Shadow Rule.** Structure is expressed with a 2px (or 1.5px quiet) outline in ink or rule-tan. A shadow may soften an edge but never replaces it, and shadows never carry color.

## Shapes

Round and rail-like. Surfaces use generous soft corners (18px for board and dock, 14px for buttons and the key, 8px for checkboxes, 6px for map labels); pills (999px) are used for chips, line-name tags, badges, and progress bars; stations are perfect circles. An interchange is a 34px circle, not a capsule: a 50/50 split of both line colors as the ring, a white center, and a 3px ink outline around it. Document rows have no radius; they are bare rows divided by hairlines. Route lines are 14-unit strokes (7-unit dotted ghost route) with round caps and joins and only 45 or 90 degree bends; every diagonal on the map is a true 45 degrees (equal run and rise: Tools 140/140 and 60/60, People 70/70 and 60/60). The train is a 36 x 22px rounded capsule (9px radius) with three small yellow windows. Borders are 2px ink for interactive and primary surfaces, 1.5px rule-tan for quiet dividers and rows.

## Components

### Buttons
- **Shape:** softly squared (14px radius), 2px ink border, minimum height 52px (quiet: 44px), weight 700 at 17px, icon 20px with a 10px gap.
- **Primary:** Ink fill (#241C14) with #FFF4D6 text and the primary lift shadow; full width (`btn-wide`) at the bottom of the dock for "Generate the map" and "Mark station complete".
- **Hover / Focus / Active:** primary hover goes to #43362A; secondary hover fills #FFF4D6; quiet hover fills Board Cream. Focus-visible is a 3px ink outline offset 3px. Active presses down 1px (`translate: 0 1px`). Color transitions 0.18s ease-out; press 0.12s.
- **Disabled:** #E7DBB8 fill, #C9B676 border, #5E5240 text, no shadow, `not-allowed` cursor ("Mark station complete" until all three tasks are checked).
- **Secondary / Quiet:** secondary is Board Cream fill with the ink border; quiet is transparent, 15px text, used for "Start over".

### Stations (the signature component)
A 44px transparent hit target around a circular dot with a text label that never relies on color. States:
- **To do:** white center inside a 24px ring in the station's line color (5px ring width).
- **Done:** center filled with the line color and a white check; the label drops to ink-secondary at weight 600. Interchange stations fill ink.
- **Current:** 34px dot, sun-yellow center inside an ink ring (7px), a pulsing 3px ink ring (`pulse` 2.1s), and a sun-yellow "You are here" pill (12px / 800, 2px ink border). Never more than one.
- **Interchange:** a 34px circle (42px when current), ring split 50/50 left and right between both line colors, white center (ink when done), and a 3px ink outline outside the ring. It is the same circle language as every other station, only larger and two-toned.
- **Selected:** dot scales 1.16 and the name is underlined (3px, offset 4px).
- **Focus:** the focus halo, and the label turns sun-yellow.
- **Labels:** 15px / 700 (14px at 900px and below) on a Board Cream plate (1px 5px padding, 6px radius), positioned by compass class (n, s, e, w, ne, se, sw) so they never sit on a line.
- **Motion:** entrance `pop` 0.6s ease-out, staggered 75ms per station (+120ms base), in visiting order; completing a station plays `stamp` (scale to 1.5 and back, 0.6s).

### Chips and Badges
- **Line chip:** pill, line-color fill, white 13px / 800 text, padding 3px 12px. Shown in the panel meta row, beside the state badge and the "Stop N of 17" count, once per line the station belongs to.
- **Line-name tag:** the same pill printed directly on the map beside each line (aria-hidden; the key and chips carry the names for assistive tech), centered on a fixed coordinate, pointer-events none.
- **State badge:** pill with a 2px ink border. Current is sun-yellow; Done is ink with cream text; To do is transparent with a #B8A670 border and ink-secondary text.

### Document rows
The upload list is hairline-divided, not boxed: a 28 x 34px PDF glyph and a text block (file name 14.5px / 700, title 14px ink-secondary, page count 14px / 600 tabular) in a two-column grid, 12px vertical and 2px side padding, a 1.5px rule-tan top border on every row but the first. No fill, no radius, no outline.

### Task rows
A two-column grid (28px checkbox, label) with 14px vertical padding and a 1.5px rule-tan divider (none above the first). The checkbox is a custom 28px square, 8px radius, 2.5px ink border; checked fills ink with a white check. Label is 17px / 600. A source line below (13.5px, ink-secondary) shows a PDF glyph, the file name in ink at weight 700, and page and match percentage in tabular numerals. Completed stations render the checkboxes disabled (#B8A670 border, #F6EED6 fill, checked #6E6150) and labels in ink-secondary.

### Progress bar
A pill track (Track Tan, 1.5px ink border, 12px high; 18px in the processing view) with an Ink fill that animates width over 0.7s ease-out. The header version is paired with "Overall progress" and an "N of 17 stations" count.

### Panel (dock)
Board Cream, 2px ink border, 18px radius, 30px padding (22px/18px at 560px), board ambient shadow. Content rises in with a 0.55s `rise` animation (10px upward, children staggered 60 to 210ms). It holds the upload list, processing stages, or station detail. The station panel head stacks the display-size station name, then a meta row (state badge, line chips, "Stop N of 17"), then, on the current station only, a "Next stop after this: <name>" line (15px, ink-secondary, name in ink bold) or a last-stop sentence, then the interchange note. The title is a programmatic focus target (tabindex -1, no outline): focus lands on it when a station opens, so screen readers announce the station.

### Map key
Board Cream plate with a 1.5px rule-tan border and 14px radius, 12px/16px padding, 14px / 600 text, in a 4-row column-flowing grid. It shows 24 x 7px line swatches (pill ends) and miniature station dots for interchange, to do, you are here, and done, so the legend matches the map exactly. The four station-state rows are hidden on the upload and processing screens, leaving the three lines. It sits inside the board's bottom-right and moves below the canvas at 900px.

### Train
A 36 x 22px ink capsule (9px radius) with three 7 x 8px yellow windows and the train halo, rotated to follow the route tangent. It rides from the completed station to the next along the route path on a 0.9 to 2.6 second cubic ease-in-out (duration scales with path length), fading and scaling in over 0.2 and 0.25s.

### Header stepper
Three numbered 28px circles joined by 4px connector bars (rule-tan, ink once reached). Active is ink-filled; done is sun-yellow with an ink border. Labels are 15px / 600 (800 when active).

## Do's and Don'ts

### Do:
- **Do** let the map lead: new surfaces sit in the dock column or on the board, and the primary action goes at the bottom of the dock as a full-width ink button.
- **Do** use the three line colors only for their lines and the things attached to them, and always pair them with a word.
- **Do** reserve sun yellow (#FFC21F) for the one current station and its echoes.
- **Do** draw with 2px ink outlines, flat fills, round caps, and only 45 or 90 degree bends (diagonals have equal run and rise).
- **Do** keep a 44px minimum hit target (52px for buttons), a 3px ink focus outline offset 3px, and a visible state change beyond color.
- **Do** use `--ease-out` cubic-bezier(0.22, 1, 0.36, 1) for UI and progress motion, `--pop` cubic-bezier(0.16, 1, 0.3, 1) for scale pops, and honor `prefers-reduced-motion` (animations collapse to 0.001ms and the pulse becomes a static ring).
- **Do** use tabular numerals for every changing count.

### Don't:
- **Don't** build a stat-card grid, data table, or sidebar nav; this is a route map, not an HR dashboard.
- **Don't** add purple gradients, emoji, stock illustration, glassmorphism, or a second typeface.
- **Don't** introduce a new accent hue; extra lines need a brief decision, not a free color.
- **Don't** use hard offset shadows or colored shadows; shadows are warm, soft, and ambient.
- **Don't** convey state by color alone (done needs the check, current needs the ring and pulse, interchanges need the split dot and outline).
- **Don't** use pure black or pure gray text or backgrounds.
- **Don't** animate decoratively; motion shows progress (draw, ride, stamp, pulse) and is removed under reduced motion.
