# PrintRelay

<img src="brand/lockup-light.png" alt="PrintRelay" height="72">

A self-hosted replacement for Google Cloud Print. Print to your home or office printers from anywhere: a phone, a laptop on another network, a script, or an iOS Shortcut.

![PrintRelay web app on desktop and phone: choose a printer at any location and print](brand/renders/web-hero.png)

```
 phone / laptop / Shortcut ──HTTPS──▶  PrintRelay server  ◀──HTTPS (outbound long-poll)──  connector app ──▶ printer
                                      (Docker on homeserv,                                    (Windows .exe / Mac .dmg /
                                       behind Pangolin)                                        Linux .deb / Docker)
```

* **Server**: web UI, job queue and API. This is the only piece that needs to be reachable from the internet.
* **Connector**: one per **location** (office, apartment, Mom's house…). It runs next to that location's printers and connects *out* to the server, the same way Cloud Print connectors did. Behind NAT? No problem: nothing needs to be port-forwarded.

```
                         ┌──────────── Office (connector) ──── Laser, Color MFP
 you / staff ──▶ server ─┼──────────── Apartment (connector) ── Inkjet
                         └──────────── Mom's house (connector) ── Brother   ← restricted: only you
```

## Features

- **Locations**: add as many as you like. Printers are grouped by location, each with online status, an address/note, and its own connector token (which you can rotate)
- **People and permissions**: separate logins with an **Admin** or **Member** role. A location is open to everyone or **restricted** to the people you pick. Members only see their own jobs, while admins see everyone's
- **Phone apps**: iPhone and Android apps that print from the share sheet. The iPhone app adds a **Print with PrintRelay** Shortcuts action, and the Android app adds a system print service so your printers appear in every app's Print menu. Sign in by scanning a QR code
- **Usage reports**: pages and jobs per person, location, or printer for any date range, plus a CSV export for billing or bookkeeping
- Printer list with live status (idle, printing, out of paper, offline), plus a company-wide default printer that each person can override
- Upload by tap, drag-and-drop, or paste. Options: copies, page ranges, duplex, color/B&W, paper size, orientation, fit-to-page, plus every PPD option the driver exposes under **Advanced**
- Job history with live status, **Cancel** (even mid-print), **Reprint**, and **View**
- Office/HTML files (`.docx`, `.xlsx`, `.pptx`, `.odt`, `.rtf`…) are converted to PDF through an optional Gotenberg sidecar
- Installable PWA. On Android it shows up in the **share sheet**
- API tokens for iOS Shortcuts, scripts, and other apps
- Jobs that were handed to a connector that then crashed are re-queued automatically (up to 3 tries)
- Files are deleted 24 h after a job finishes. Job records (who printed what, where) are kept for 365 days for reports. Both are configurable
- Each CUPS job title includes the username, so banner pages and printer logs show who sent the job

## Screenshots

**Web app.** Every place and printer appears on one board, with plain statuses (*Ready*, *Busy printing*, *Needs attention*, *Offline*). Files sent to an offline place wait and print when it reconnects. It works with a keyboard and screen readers, in light and dark mode.

![Jobs, Print (dark), Usage and Settings in the PrintRelay web app](brand/renders/web-screens.png)

**Desktop connector app (Windows and macOS).** It uses the same design as the web app: the same navy header, the same printer board and the same status words. It shares this computer's printers, shows every printer on your account, prints to any place, and minimizes to the tray or menu bar.

![PrintRelay connector on Windows 11: every printer on the account, grouped by place, with the tray menu open](brand/renders/render-windows.png)

![PrintRelay connector on macOS in dark mode, with the menu bar menu open](brand/renders/render-macos.png)

![Every screen of the desktop connector: first run, This computer, My printers, Print, Jobs and Settings](brand/renders/desktop-screens.png)

<details><summary>More: brand sheet</summary>

![PrintRelay logo, app icons, tray states and palette](brand/renders/brand-sheet.png)

</details>

The design system used by the web app and the desktop connector ("Departure board": navy shell, transit-yellow signal, Overpass type) is documented in [DESIGN.md](DESIGN.md).

## Quick start (homeserv)

```bash
mkdir -p /mnt/two/Containers/printrelay && cd /mnt/two/Containers/printrelay
# copy docker-compose.yml + .env.example here
cp .env.example .env    # set PRINTRELAY_ADMIN + PRINTRELAY_PASSWORD
docker compose up -d printrelay printrelay-gotenberg
```

1. Open `http://homeserv:8631` (or expose it through Pangolin, e.g. `print.strasserco.com`) and sign in with your admin username and password.
2. **Settings → Locations → Add location** for each place with printers, for example *Office*, *Apartment*, and *Mom's house* (set to restricted). Each one shows a **setup code** plus install steps for Windows, Mac, Linux, and Docker.
3. Install the connector on a computer at each location and paste the setup code (see below). Within a few seconds its printers appear under **Print**, grouped by location.
4. **Settings → People → Add person** for each staff member. Leave the password blank to generate a temporary one, which they can change later. Tick any restricted locations they should be able to use.

## Locations and permissions

| | Admin | Member |
|---|---|---|
| Print to open locations | ✓ | ✓ |
| Print to restricted locations | ✓ all | only the ones they're given |
| See jobs | everyone's (filter by person or location) | only their own |
| Cancel, reprint, or view a job's file | anyone's | only their own |
| Usage reports and CSV | ✓ | – |
| Manage locations, people, and printers | ✓ | – |
| Create API tokens | ✓ (and can revoke anyone's) | ✓ (their own; jobs are logged under them) |

You can't demote or disable the last admin. If you get locked out, restart the server with `ADMIN_RESET=true` to reset the `ADMIN_USERNAME` password back to `ADMIN_PASSWORD`, then remove that line again.


> **Behind a reverse proxy:** connectors hold a request open for up to 25 s, so keep the proxy's read timeout at 60 s or more. That's the default for Pangolin, Traefik, Caddy, and NPM. Set `COOKIE_SECURE=true` if your proxy doesn't send `X-Forwarded-Proto`.

## Connectors: installing one at each location

Only the **server** runs in Docker. At each location, install the connector on any computer that stays on and can see the printers. Each installer asks for one thing: the **setup code** shown when you add a location (or click **New setup code**).

| Platform | Install | How it runs | Prints through |
|---|---|---|---|
| **Windows 10/11** | `PrintRelay-Connector-Setup.exe`. Per-user install, no admin rights needed | App window that minimizes to the tray, starts with Windows | The Windows spooler, via a bundled SumatraPDF (PDFs and images) and Notepad (text) |
| **macOS** | `PrintRelay-Connector-macOS-AppleSilicon.dmg` / `-Intel.dmg`, then drag to Applications | App window that hides to the menu bar, starts at login | macOS's built-in CUPS (whatever is in Printers & Scanners) |
| **Linux** | `sudo apt install ./printrelay-connector_all.deb` | systemd service, starts at boot | CUPS |
| **Docker** | `-e SETUP_CODE=PR1:…`, see below | container | the host's CUPS, or the container's own (network printers) |

### The desktop app (Windows and macOS)

Clicking the tray or menu-bar icon opens the PrintRelay window:

- **This computer**: connection status in plain words, every printer on this machine with a **Share** checkbox (Shared or Private), and the jobs it printed recently.
- **My printers**: sign in with your PrintRelay account to see every printer you can use at every location, grouped by location with live status. You can set your default printer, and admins can rename or hide printers for everyone.
- **Print**: works like the web app's Print tab. Drop in a file, pick a printer on the board, and press **Print** (or Ctrl/Cmd + Enter). If the place is offline, the button reads **Queue for (place)** and the file prints when that place reconnects.
- **Jobs**: your jobs (admins can switch to everyone's), with Cancel and Reprint.
- **Settings**: move the computer to another location with a new setup code, toggle start-at-sign-in, sign out, show the log, or quit.

**Minimize or close the window and it goes to the tray.** PrintRelay keeps printing, and the first time you close it a notification says so. Clicking the icon, picking a page from the tray menu, or launching the app again brings the window back. **Quit PrintRelay** (in the tray menu or Settings) is the only way to stop it. At sign-in it starts hidden in the tray.

Signing in creates a token for that computer ("Desktop app · PC-NAME"), and the password is never stored. Signing out revokes the token, and so does revoking it in the web app under Settings → API tokens. Sharing printers doesn't need an account at all.

The window runs on the system web view: WebView2 on Windows, which comes with Windows 11 and current Windows 10, and WebKit on macOS. If WebView2 is missing, the same screens open in your default browser instead.

**Windows silent install** (RMM or GPO): `PrintRelay-Connector-Setup.exe /VERYSILENT /SETUPCODE=PR1:…`. Virtual printers like "Microsoft Print to PDF" and OneNote are hidden.

**macOS:** builds aren't signed unless you add an Apple Developer ID, so the first launch shows a warning. Open **System Settings → Privacy & Security → Open Anyway** once. To sign and notarize automatically, add the `MACOS_*` / `APPLE_*` secrets listed in `connector/packaging/macos/build.sh`.

**Linux commands:** `sudo printrelay-connector setup PR1:…` · `sudo printrelay-connector status` · `printrelay-connector printers` · `journalctl -u printrelay-connector -f`

**Building the installers:** push a tag (`git tag v1.0.0 && git push --tags`) and `.github/workflows/release.yml` builds all four on GitHub's Windows, macOS (Apple Silicon and Intel), and Linux runners, then attaches them to a release. The web UI links to `…/releases/latest/download/<file>`. If the repo is private, set `CONNECTOR_DOWNLOADS_URL` on the server to wherever you host the files. You can also build locally with `connector/packaging/{windows/build.ps1, macos/build.sh, linux/build-deb.sh}`.

### Docker connector (optional)

**A. The host already has CUPS with the printers set up:**

```yaml
environment:
  SETUP_CODE: PR1:...            # or SERVER_URL + CONNECTOR_TOKEN
  CUPS_SERVER: /run/cups/cups.sock
volumes:
  - /run/cups:/run/cups
```

**B. Network printers only, with no CUPS on the host.** The container runs its own CUPS and adds any AirPrint or IPP Everywhere printer by URI, with no drivers needed:

```yaml
environment:
  SETUP_CODE: PR1:...
  EMBEDDED_CUPS: "true"
  PRINTERS: "Office_Laser=ipp://192.168.50.40/ipp/print;Kitchen=ipp://192.168.50.41/ipp/print"
  DEFAULT_PRINTER: Office_Laser
volumes:
  - /mnt/two/Containers/printrelay/cups:/etc/cups
```

To find a printer's URI, run `ippfind`, or try `ipp://<printer-ip>/ipp/print`. That path works for most HP, Brother, Canon, and Epson models.

| Setting (env var, or key in `connector.json`) | Default | |
|---|---|---|
| `INCLUDE_PRINTERS` / `EXCLUDE_PRINTERS` (`include` / `exclude`) | all | Printer names to share or hide |
| `HEARTBEAT_SECS` | 30 | How often printer status is refreshed |
| `MAX_PARALLEL` | 2 | Jobs handled at once |
| `TLS_VERIFY` | true | Set to `false` only for self-signed testing |

## Phone apps (iPhone and Android)

Native apps live in `mobile/`. With them you can print from your phone to any printer at any location.

**Signing in:** in the web app, open **Settings → Phones & tablets → Connect a phone** and scan the QR code with the phone's camera (or with the app's **Scan QR code** button). The code works once and expires after 10 minutes. You can also type the server address with a username and password, or a pairing code. Each phone gets its own token (for example "iPhone app · Michael's iPhone"), which you can revoke in Settings → API tokens.

Both apps have **Printers** (grouped by location, with live status and a default printer), **Print** (pick a file or photo, choose a printer, copies, pages, two-sided and color), **Jobs** (live status, cancel, reprint) and **Settings**.

### iPhone and iPad (iOS 17+)
- **Share sheet:** tap Share → **PrintRelay** in any app (Files, Photos, Mail, Safari's PDF, Office apps). Pick a printer and print without opening the app.
- **Shortcuts:** the app adds a **Print with PrintRelay** action. Its inputs are one or more files, a printer (searchable, or leave it empty for your default), copies, two-sided, color and pages. It returns the job IDs. A second action, **Get PrintRelay Job Status**, lets a shortcut wait on or report a job.
  - *A printer-specific share sheet button:* create a shortcut, turn on **Show in Share Sheet**, and add **Print with PrintRelay** with *Files = Shortcut Input* and the printer set to, say, "Office laser". It then appears in every share sheet as a one-tap "Print at the office".
  - Siri: "Print with PrintRelay".
- HEIC photos are converted to JPEG automatically.
- **Building it:** `brew install xcodegen && cd mobile/ios && xcodegen && open PrintRelay.xcodeproj`. Pick your team under Signing & Capabilities for both targets, then run. The bundle IDs are `com.strasserco.printrelay` and `.share`, and the App Group is `group.com.strasserco.printrelay`.
- **TestFlight:** add the `APPLE_TEAM_ID`, `ASC_KEY_ID`, `ASC_ISSUER_ID` and `ASC_KEY_P8_BASE64` secrets (an App Store Connect API key). `mobile.yml` then archives and uploads each build. The app record needs to exist in App Store Connect first.

### Android (8.0+)
- **Share sheet:** tap Share → **PrintRelay** from any app. Your default and recent printers also appear as one-tap targets at the top of the share sheet, and on a long-press of the app icon.
- **System printing:** turn on the PrintRelay print service (Settings → Connected devices → Printing, or the button in the app's Settings). Your PrintRelay printers, at every location, then appear in the **Print** menu of Chrome, Gmail, Google Photos, Docs and any other app.
- **Getting it:** `PrintRelay-Android.apk` is attached to each release. You can also build it with `cd mobile/android && ./gradlew assembleRelease`.
- **Signing:** set the `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS` and `ANDROID_KEY_PASSWORD` secrets so every build is signed with the same key, which lets updates install over the previous version. Make a key with: `keytool -genkeypair -v -keystore printrelay.keystore -alias printrelay -keyalg RSA -keysize 4096 -validity 10000`

### Scripts and other tools
Any HTTP client can print with an API token: `POST /api/jobs` with a `file` form field (see [API](#api)).

## API

Interactive docs are at `/api/docs`. The main call:

```bash
curl -H "Authorization: Bearer pra_..." \
  -F file=@invoice.pdf -F location=Office -F printer="Laser" -F copies=2 -F sides=two-sided-long-edge \
  https://print.strasserco.com/api/jobs
```

Advanced options go in an `options` JSON field: `{"copies":1,"page_ranges":"1-3","color":"monochrome","media":"A4","orientation":"landscape","fit_to_page":true,"advanced":{"InputSlot":"Manual"}}`.

Admin-only reporting endpoints: `GET /api/usage?start=2026-12-01&end=2026-12-31&group=user|location|printer` and `GET /api/usage.csv?start=…&end=…`.

Job states move through `queued → dispatched → printing → done | failed | canceled`.

## Security notes

- Each person has their own account, and passwords are stored as PBKDF2-SHA256 hashes. Sessions last 30 days as HTTP-only cookies. Changing a password signs out that person's other sessions, and disabling an account signs it out everywhere.
- After 8 failed sign-ins in 10 minutes, an IP address is blocked from trying again for a while.
- Connector and API tokens are random 256-bit values, stored only as SHA-256 hashes. Revoke them in Settings.
- Every print option is checked against an allowlist and passed to `lp` as an argument list (never through a shell), so a request can't inject commands.
- Connectors only see jobs for their own printers.

## Limitations

- Windows connectors only report a job as done once it leaves the Windows print queue. PostScript files can't be printed on Windows; send PDFs.
- The Windows and Mac connectors run while someone is signed in to that computer. For a printer that has to work with nobody signed in, use a Linux box or Pi, or Docker.
- Whether a job printed is the operating system's view of it. If CUPS or the Windows spooler says done, PrintRelay says done, even if the printer later jams.
- No IPP/AirPrint endpoint on the server yet, so devices can't add PrintRelay as a native printer. You print through the web UI, the share sheet, a Shortcut, or the API.

## License

Copyright © 2026 Michael Strasser. All rights reserved. The source code is published for viewing only: it may not be used, copied, modified, hosted or redistributed without written permission. See [LICENSE](LICENSE). Third-party components keep their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
