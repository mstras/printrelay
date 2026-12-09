---
name: PrintRelay
description: Self-hosted, multi-location printing, read like a departure board.
colors:
  shell-navy: "#0e2a47"
  shell-ink: "#ffffff"
  shell-muted: "#c3cfdc"
  transit-yellow: "#ffcc00"
  on-yellow: "#0e2a47"
  daylight-ground: "#ffffff"
  card: "#ffffff"
  sunk-grey: "#f3f5f8"
  ink: "#13263b"
  muted-ink: "#5a6b7e"
  hairline: "#dde3ea"
  board-rule: "#0e2a47"
  status-ok: "#1a7f37"
  status-warn: "#946300"
  status-bad: "#c4202b"
  night-ground: "#070d14"
  night-card: "#0d1621"
  night-sunk: "#111c29"
  night-ink: "#e8eef5"
  night-muted: "#9aaabb"
  night-hairline: "#25364a"
  night-rule: "#5d7591"
  night-link: "#8fb6ff"
  night-primary: "#d7e4f2"
  night-ok: "#3fb950"
  night-warn: "#d9a43a"
  night-bad: "#ff6b6b"
typography:
  display:
    fontFamily: "Overpass, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "30px"
    fontWeight: 700
    lineHeight: 1.1
  destination:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.15
  row-title:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "21px"
    fontWeight: 600
    lineHeight: 1.2
  headline:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 700
  title:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "18px"
    fontWeight: 700
  body:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: "\"tnum\" 1"
  status:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 600
  label:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 600
  column-head:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 700
    letterSpacing: "0.06em"
rounded:
  tab: "3px"
  cell: "4px"
  control: "6px"
  surface: "8px"
  pill: "99px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  xxl: "32px"
components:
  button-default:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "10px 16px"
  button-small:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "6px 12px"
  button-primary:
    backgroundColor: "{colors.shell-navy}"
    textColor: "{colors.shell-ink}"
    rounded: "{rounded.control}"
    padding: "10px 16px"
  button-print:
    backgroundColor: "{colors.transit-yellow}"
    textColor: "{colors.on-yellow}"
    rounded: "{rounded.control}"
    height: "56px"
    width: "100%"
  button-print-disabled:
    backgroundColor: "#2c4861"
    textColor: "{colors.shell-muted}"
  nav-tab:
    textColor: "{colors.shell-muted}"
    padding: "0 12px"
    height: "44px"
  nav-tab-active:
    textColor: "{colors.shell-ink}"
  board-row:
    textColor: "{colors.ink}"
    padding: "10px 12px 10px 0"
    height: "72px"
  board-row-hover:
    backgroundColor: "{colors.sunk-grey}"
  board-row-selected:
    backgroundColor: "{colors.transit-yellow}"
    textColor: "{colors.on-yellow}"
  send-panel:
    backgroundColor: "{colors.shell-navy}"
    textColor: "{colors.shell-ink}"
    rounded: "{rounded.surface}"
    padding: "24px 26px 22px"
  document-strip:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.surface}"
    padding: "8px 12px 8px 8px"
  options-summary:
    backgroundColor: "{colors.sunk-grey}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "14px 16px"
  input:
    backgroundColor: "{colors.sunk-grey}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "10px 11px"
  badge:
    textColor: "{colors.muted-ink}"
    rounded: "{rounded.pill}"
    padding: "1px 7px"
  badge-default:
    backgroundColor: "{colors.shell-navy}"
    textColor: "{colors.shell-ink}"
    rounded: "{rounded.pill}"
    padding: "1px 7px"
  card:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.surface}"
    padding: "18px"
---

# Design System: PrintRelay

## Overview

**Creative North Star: "The Departure Board"**

Places are destinations. The Print page reads like a station board: every printer is one row in a fixed column rhythm (place, printer, status, address), scanned at a glance, and the one you are leaving from sits on a yellow band. The shell is transit signage: a deep navy bar with white lettering, a daylight-white ground, and a single signal colour that marks only what you chose and the act of sending it.

The system is calm, dense and literal. Status is said in words and in state colour, never decoration. Depth comes from the navy shell and the navy send panel against the white ground, plus row rules; there are no shadows. Motion appears once, where a departure board would move: a status that just changed rolls in like a flap and holds its highlight with what it was and how long ago it changed.

This is the shipped Print tab. Jobs, Usage and Settings share the shell, tokens and type but still use the earlier stacked-card layout; they are not yet redesigned. The connector's desktop window (`connector/printrelay_connector/assets/desktop.html`) follows this system as of v1.3.0: the same navy shell with yellow tab underline, self-hosted Overpass, ruled boards for its own printers and for every printer on the account, the Print tab's yellow destination band and navy send panel, and the same status words. Its first-run screen sits on the navy ground like the web sign-in.

**Key Characteristics:**
- Navy signage shell (#0e2a47) in both light and dark mode.
- One signal colour, transit yellow, for the chosen destination, the Print/Queue action and the active-tab underline.
- Printers as a ruled board, not cards: column headers over a 2px navy rule, 1px hairlines between rows.
- Overpass, a highway-signage face, for everything, with tabular figures on by default.
- State colour (green, amber, red, grey) only on status.
- Flat: no shadows; depth from navy surfaces and rules.

## Colors

A navy-and-daylight transit palette with one yellow signal and four status tones.

### Primary
- **Shell Navy** (`shell-navy`): the app bar, the "Ready to send" panel, the 2px rule under the board's column headers, focus rings on light ground, default-printer badge, primary (non-Print) buttons and the radio accent. The same navy holds in dark mode.
- **Transit Yellow** (`transit-yellow`) with **Navy on Yellow** (`on-yellow`): the selected board row's full band, the Print / Queue button, and the 4px active-tab underline. The build also uses it for focus outlines on navy surfaces and for text selection.

### Neutral
- **Daylight Ground** (`daylight-ground`) and **Card** (`card`): page and container surfaces; both white in light mode.
- **Sunk Grey** (`sunk-grey`): row hover, the folded options summary, input fills.
- **Ink** (`ink`): body text, a navy-tinted near-black.
- **Muted Ink** (`muted-ink`): addresses, meta, form labels, offline rows.
- **Hairline** (`hairline`): row dividers, control borders, card borders.
- **Shell Muted** (`shell-muted`): secondary text and idle tabs on navy.

### Status
- **Ready Green** (`status-ok`), **Busy Amber** (`status-warn`), **Attention Red** (`status-bad`), and Muted Ink for offline: the status dot and label in each row, the send panel's status line, and job states. Amber and red also tint the inline printer warnings (9% / 7% fills).

### Dark mode
Night ground (`night-ground`) near-black with night card and sunk steps, night ink and muted text, night hairline and rule. The shell stays Shell Navy; transit yellow is unchanged. Links and focus switch to a soft blue (`night-link`); navy-filled buttons invert to `night-primary` with navy text. Status tones lift to `night-ok`, `night-warn`, `night-bad`.

### Named Rules
**The Single Signal Rule.** Transit yellow marks exactly three things: the chosen destination row, the Print/Queue action, and the active tab. Nothing else is painted yellow; its rarity is what makes the chosen place findable in one glance.

**The Status-Only Tone Rule.** Green, amber, red and grey appear only on printer and job status (and the warnings that explain a status). They are never decoration, never buttons, never brand.

**The Navy Shell Rule.** The app bar and send panel are Shell Navy in both modes; dark mode darkens the ground around the shell, not the shell itself.

## Typography

**Display Font:** Overpass (self-hosted variable woff2, weights 100–900; latin and latin-ext subsets) with system-ui fallback
**Body Font:** Overpass
**Label/Mono Font:** Overpass for labels; a system monospace stack only for tokens, codes and raw output.

**Character:** One signage face at a fixed px scale. Weight, not family, carries hierarchy; tabular figures are on globally so counts, times and pages line up.

### Hierarchy
- **Display** (700, 30px, 1.1): the page title ("Print"); 26px at ≤980px.
- **Destination** (700, 26px, 1.15): the place · printer restated in the send panel; 17px, two-line clamp in the pinned bar.
- **Row title** (600, 21px, 1.2): printer name on a board row; 19px on phones.
- **Headline** (700, 20px): board heading ("Print at"); also the Print button label at 20px.
- **Title** (700, 18px): file name in the document strip and send panel; card headings on other tabs.
- **Body** (400, 16px, 1.45): default text; the place column is 16px/700.
- **Status** (600, 15px): status labels; 14px on phones.
- **Label** (600, 14px): form labels (muted), board meta, addresses, panel keys.
- **Column head** (700, 12px, 0.06em, uppercase): board column headers only.

### Named Rules
**The One Face Rule.** Overpass for every role. Never introduce a second display face.

**The Tabular Rule.** Figures are tabular everywhere (`font-variant-numeric: tabular-nums` on the body), so status times and counts don't jitter as they tick.

## Layout

Print tab: a two-column grid inside a 1240px main (padding 28px 24px), the work column `minmax(0,1fr)` and a 340px send column, 32px gap. The send column is sticky at 84px from the top. Jobs, Usage and Settings centre at 860px.

The board is one CSS grid shared by its header and rows: 44px marker, place `minmax(100px,.6fr)`, printer `minmax(0,1.3fr)`, status `minmax(0,1.6fr)`, address 150px right-aligned; 12px column gap, rows at least 72px tall.

Responsive behaviour:
- **≤980px:** single column; the address column drops and the board keeps a four-column grid (marker, place, printer, status). The send panel becomes a bar pinned to the bottom (safe-area aware) showing state, destination and the Print button; main gains 150px bottom padding and the page scroll-pads 120px so the bar never covers the last row.
- **≤640px (phones):** column headers hide and each row stacks to two lines: printer name on top, then place ∙ status. The "Change file" label is read out but not drawn; the Print button shows its short label. Header tightens and the signed-in name collapses to its avatar.
- **≤520px:** paired option fields go single column.

Spacing rhythm runs on 4 / 8 / 12 / 16 / 24 / 32px, with 18–22px used for panel padding and 30px above the board heading.

## Elevation & Depth

Flat. No box-shadows are used as elevation. Depth comes from tone: the navy shell and navy send panel stand off the white (or near-black) ground, the board is defined by rules, and hover is a sunk-grey fill. Inset shadows appear only as line devices (the tab underline).

### Shadow Vocabulary
- **Tab underline** (`box-shadow: inset 0 -4px 0 #ffcc00`): active nav tab; idle tabs carry a transparent 3px inset.

### Named Rules
**The Rules-Not-Shadows Rule.** Separate with a 2px navy rule under headers and 1px hairlines between rows. If something needs to stand out, change its tone, not its elevation.

## Shapes

Gently squared. Controls (buttons, inputs, the options summary) use a 6px radius; surfaces (send panel, document strip, cards) use 8px; the status-change cell 4px; the file-type glyph in the document strip is a 3px-cornered page outline. Badges are full pills. Selection marks and the avatar are circles. Board rows themselves are unrounded full-width bands bounded by rules; the selected band runs edge to edge. The pinned bottom bar drops its radius to 0.

## Components

### Buttons
Plain, confident, labelled in words.
- **Shape:** 6px radius, 1px border.
- **Default:** card fill, hairline border, ink text, 600 weight, 10px 16px; small variant 6px 12px at 14px.
- **Primary:** Shell Navy fill with white 700 text, for non-Print commits (sign in, save).
- **Print / Queue:** transit yellow fill, navy 700 text, full width, 56px tall, 20px label; reads "Queue for ‹place›" when the place is offline. Disabled on navy becomes a navy-tinted slab with shell-muted text, not a faded yellow.
- **Link button:** no fill, muted 600 underlined text, for low-weight actions like Remove.
- **Danger:** default button with red text.
- **Focus:** 2px outline offset 2px in navy on light ground, yellow on navy surfaces.

### Board row (signature)
A radio row that reads like a departure line.
- **Structure:** circular 20px mark, place (16px/700), printer name (21px/600, Default badge inline), status (dot + words), address (14px muted, right).
- **States:** hover sunk grey; selected is a full transit-yellow band with all text in navy; offline dims place and name to muted; keyboard focus draws a 3px inset navy outline on the whole row.
- **Status change:** when a status changes, the status cell takes an 11% tint of its own status tone and adds "was ~~old~~ ∙ changed N s ago", ticking each second and held 60 seconds. It rolls in once (0.5s, `cubic-bezier(.16,1,.3,1)`, rotateX from −80°, origin top); with reduced motion it simply appears. On the selected row the tint clears so the yellow band stays clean.

### Send panel (signature)
The departure ticket: restates file and destination beside the action.
- **Style:** Shell Navy, 8px radius, 24px 26px 22px padding, a 10% light border.
- **Content:** state line, file name, "will print at", destination (26px/700), address, then a divided list of copies, pages and printer status, then the Print button and the Ctrl/Cmd+Enter hint.
- **≤980px:** pinned full-width bottom bar with only state, destination and Print.

### Document strip
The whole strip is the file button. A 34×42 page glyph with the file type, the name (18px/700) and size, a bordered "Change file" action and a Remove link. Empty state is a 2px dashed border; while dragging over the page, the border goes solid navy with a 9% navy wash.

### Options summary
A sunk-grey disclosure that folds every print option into one line ("1 copy ∙ All pages ∙ Printer's settings") with an underlined Change. Open, it reveals paired fields and a nested Advanced section.

### Inputs / Fields
- **Style:** sunk-grey fill, 1px hairline, 6px radius, 10px 11px padding, labels above in 14px/600 muted.
- **Focus:** the shared 2px outline. Checkboxes and radios use the navy accent.

### Navigation
Tabs in the navy bar: 600 weight, shell-muted, 44px tall, white on hover. The current tab is white with a 4px yellow underline flush to the bar's bottom edge, and carries `aria-current`. On phones the bar tightens and scrolls horizontally if needed.

### Chips and badges
Pill badges at 11px: neutral (hairline border, muted text) and Default (navy fill, white 700 text).

### Inline warnings
Under the board, a warning note restates a problem in words: amber 50% border with 9% amber fill; a missing printer uses red at 45% / 7%.

### Cards / Containers
Used on Jobs, Usage and Settings, not on the Print tab: card fill, 1px hairline, 8px radius, 18px padding, 16px apart.

## Do's and Don'ts

### Do:
- **Do** keep transit yellow (#ffcc00) to the selected destination row, the Print/Queue action and the active-tab underline.
- **Do** list printers and other destinations as a ruled board with one shared column grid and a 2px navy header rule.
- **Do** say status in words next to its dot, in the status tone, and say offline or needs-attention in the board and the send panel before Print is pressed.
- **Do** mark a status change with a tint from its own tone, "was X ∙ changed N s ago", one roll-in, and no motion under reduced-motion.
- **Do** keep the shell Shell Navy (#0e2a47) in dark mode, on a near-black ground (#070d14).
- **Do** keep the board's column grid down to 641px and stack rows only on phones; pin the send panel as a bottom bar at ≤980px.
- **Do** use Overpass with tabular figures for every role.

### Don't:
- **Don't** paint any other surface, link, icon or highlight transit yellow.
- **Don't** use green, amber, red or grey for anything but status.
- **Don't** put the printer list inside stacked cards on the Print surface.
- **Don't** add drop shadows for elevation; change tone or add a rule instead.
- **Don't** add a second typeface beyond the monospace used for tokens and codes.
