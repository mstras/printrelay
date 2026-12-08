# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

Design scope is the web dashboard (`server/app/static/index.html`, an installable PWA) and the connector's desktop window (`connector/printrelay_connector/assets/desktop.html`, shown in WebView2 on Windows and WebKit on macOS, or the default browser as a fallback). The native iPhone (`mobile/ios`) and Android (`mobile/android`) apps are out of scope for design work for now.

## Users

- **Admin (the owner):** runs the self-hosted server for a small business and for family locations on the same server. Adds locations and people, restricts locations, manages printers and tokens, and pulls usage reports and CSVs for billing and bookkeeping.
- **Members:** office staff and family members. They sign in to print a file to a printer at an allowed location, check whether it printed, and cancel or reprint their own jobs. Many are not technical.
- **Whoever sets up a connector:** installs the connector on a computer that stays on at each location, pastes a setup code, and chooses which local printers are shared. Later uses the desktop window to check status and print.

## Product Purpose

A self-hosted replacement for Google Cloud Print. People print to home and office printers from anywhere: a phone, a laptop on another network, a script, or an iOS Shortcut. Success means a job sent from anywhere comes out of the right printer, and the person can see that it did.

## Positioning

Self-hosted and multi-location. One server reachable from the internet, plus a connector at each location that connects outbound, so nothing has to be port-forwarded. Per-person accounts with Admin and Member roles, restricted locations, and per-person usage reporting suit a small office and a family on the same install.

## Operating Context

- Server runs in Docker on a home server, behind a reverse proxy (Pangolin), at a URL such as `print.strasserco.com`.
- Connectors run at each location (office, apartment, a parent's house) as a Windows tray app, a macOS menu-bar app, a Linux service, or a Docker container.
- Printing also happens from the iPhone and Android share sheets, the Android print service, iOS Shortcuts, and the HTTP API with tokens.
- Admin setup flow: Settings → Locations → add a location → setup code → install the connector → printers appear under Print. Then Settings → People to add staff.

## Capabilities and Constraints

- **Web app areas:** Print (upload by tap, drag or paste; copies, page ranges, duplex, color, paper size, orientation, fit to page, plus Advanced driver options), printers grouped by location with live status (idle, printing, out of paper, offline), Jobs (live status, cancel, reprint, view), Settings (locations, people, printers, phones and tablets with QR pairing, API tokens), usage reports and CSV export (admins).
- **Desktop window pages:** This computer (connection status, Shared/Private switch per printer, recent jobs), My printers, Print a file, Jobs, Settings.
- **Roles:** Admins see and manage everything; Members see only their own jobs and the locations they are allowed.
- **Job states:** queued → dispatched → printing → done | failed | canceled.
- **Terminology:** location, connector, setup code, printer, job, person, Admin, Member, restricted location, API token.
- **Technical:** the web app is a single static HTML file served by a FastAPI server with no build step. The desktop window is a static HTML page in the system web view. Office files are converted to PDF through an optional Gotenberg sidecar.
- **Limitations to keep honest in the UI:** "done" means the operating system's spooler says done, not that the paper came out; Windows can't print PostScript; Windows and Mac connectors only run while someone is signed in; there is no IPP/AirPrint endpoint on the server yet.

## Brand Commitments

None binding. The owner confirmed that everything visual, including the current logo and lockups in `brand/`, is open to change. The product name is PrintRelay.

## Evidence on Hand

- Brand assets: `brand/icon.svg`, `brand/lockup-light.svg`, `brand/lockup-dark.svg`, renders in `brand/renders/`.
- Product documentation: `README.md`, release notes in `.github/release-notes.md`.
- No testimonials, customer names, metrics or press exist. Do not invent any.

## Product Principles

1. Printing must feel certain: always show where a job is and whether it printed.
2. Two audiences on one install: an admin running a small business, and family members who are not technical. Neither should have to read docs.
3. Location is the organizing idea: printers, permissions and setup all hang off locations.
4. Plain words over jargon. Explain setup codes, tokens and connectors in the moment they are needed.
5. The web app and the desktop window are the same product and should feel like it.
