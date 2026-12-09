---
version: 1
slug: "server-app-static-index-html"
primary_target: "server/app/static/index.html"
related_targets: []
---

# Print (home) surface

Scope: the signed-in Print tab of the web app (`server/app/static/index.html`, `#tab-print`), plus the app shell (header, nav, tokens) it shares with Jobs, Usage and Settings. Mode: Operate.

Audience and task: office staff at a desk in daylight and people on a phone away from the printer. The real decision each time is which place a file prints at; regulars print the same way every time and must not be slowed. Must not feel playful or cute. Options (copies, two-sided, paper size) stay one click away.

Constraints: single static HTML file, no build step; standard web controls only; everything from steps 1 and 2 stays (honest offline/needs-attention warnings, radio-group printers with keyboard and screen-reader support, focus kept across the 15 s refresh, contrast fixes).

Memorable moment: the place you chose sits on a yellow band, and a printer whose status just changed holds a highlight with "changed 4 s ago".

## Direction contract

THESIS: Places are destinations. The Print page is a departure board: every printer is a row in one fixed column rhythm (place, printer, status, address), read at a glance like a station board. It refuses the category default of stacked settings cards with a printer list inside one of them.

OWN-WORLD: Committed shell: deep navy app bar (#0e2a47) with white signage type; daylight white ground; one signal colour, transit yellow (#ffcc00), reserved for the chosen destination and the Print action, nothing else. State colours green/amber/red/grey only on status. Overpass (highway-signage lettering) for everything, fixed rem scale, tabular figures in status columns, row rules instead of cards on the Print tab.

STORY: The visitor sees which file is ready, scans the board for where it can print right now, picks a row (or keeps their usual one), and prints from a panel that restates file and destination. If a place is offline or needs paper, the board and panel say so in words before they press Print.

FIRST VIEWPORT: Navy bar: PrintRelay mark left, Print/Jobs/Usage/Settings with a yellow underline on the current tab, signed-in name right. Left column (about two thirds): page heading "Print", a document strip (file name, size, Change/Remove; empty state invites choose/drop/paste), then "Print at" board with column headers and radio rows, the selected row on a full yellow band; options collapsed to one summary line with Change. Right column: a navy "Ready to send" panel with file, "will print at" place · printer, address, copies/pages/status rows, a large yellow Print button and the Ctrl/Cmd+Enter hint; offline note below. On phones the board stacks and the panel becomes a bar pinned to the bottom with destination and Print.

FORM: Departure board, position 1 of the ordered grounded list (chosen by the user as Impeccable's pick over the assigned office-form direction). seed:673e0e97fb705a4e. Signature move: a status change holds a highlight with "changed N s ago" and the old status struck through, like a departure board update.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
