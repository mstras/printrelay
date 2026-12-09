## PrintRelay v1.3.0 — the desktop app joins the departure board

The Windows, macOS and Linux connector window now looks and reads like the web app.

### Connector window
- **Same look as the web app.** Navy header with the yellow tab underline, the Overpass typeface (bundled, works offline), flat ruled boards instead of cards, and light/dark themes that follow your system.
- **This computer** shows the connection in words ("Connected as Apartment, 2 of 3 printers shared"), a board of local printers with a Share checkbox per row, and what printed here recently.
- **My printers** lists every printer on your account grouped by place, online places first, with Print here, Make default, and (admins) Rename and Hide.
- **Print** matches the web Print tab: pick a printer on the board (the chosen one gets the yellow band), options fold into a one-line summary, and a navy send panel with a yellow Print button. Offline places get **Queue for <place>**; a missing printer or one that needs attention gets a plain-words warning before you send. Status changes are highlighted for a minute. Ctrl/Cmd + Enter prints.
- **Jobs** and **Settings** use the same rows and section rules as the web app; a count of active jobs shows on the Jobs tab.
- **First run** sits on the navy ground with a single setup-code card.
- Same status wording everywhere: Ready, Busy printing, Needs attention, Offline; Waiting, Sending, Printing, Done, Failed, Canceled.
- Accessibility: real radio and checkbox controls, labelled icon buttons, visible focus rings, reduced-motion respected.

### Also
- README renders refreshed for the new desktop window.
- Version 1.3.0 across server, connector and mobile apps. No server or protocol changes; 1.2 connectors keep working.
