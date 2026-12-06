# PrintRelay

<img src="brand/lockup-light.png" alt="PrintRelay" height="72">

A self-hosted replacement for Google Cloud Print. Print to your home or office printers from anywhere: a phone, a laptop on another network, a script, or an iOS Shortcut.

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

**Upgrading from v1:** the database migrates itself on startup. The first admin is created from `ADMIN_USERNAME` and `ADMIN_PASSWORD`. Existing connectors become locations, which are open to everyone by default. Existing API tokens move to the admin, and everyone signs in again.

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

- **This computer**: connection status, every printer on this machine with a **Shared/Private** switch, and the jobs it printed recently.
- **My printers**: sign in with your PrintRelay account to see every printer you can use at every location, grouped by location with live status. You can set your default printer, and admins can rename or hide printers for everyone.
- **Print a file**: drop in a file and send it to any of your printers, at any location.
- **Jobs**: your jobs (admins can switch to everyone's), with Cancel and Reprint.
- **Settings**: move the computer to another location with a new setup code, toggle start-at-sign-in, sign out, show the log, or quit.

**Minimize or close the window and it goes to the tray.** PrintRelay keeps printing, and the first time you close it a notification says so. Clicking the icon, picking a page from the tray menu, or launching the app again brings the window back. **Quit PrintRelay** (in the tray menu or Settings) is the only way to stop it. At sign-in it starts hidden in the tray.

Signing in creates a token for that computer ("Desktop app · PC-NAME"), and the password is never stored. Signing out revokes the token, and so does revoking it in the web app under Settings → API tokens. Sharing printers doesn't need an account at all.

The window runs on the system web view: WebView2 on Windows, which comes with Windows 11 and current Windows 10, and WebKit on macOS. If WebView2 is missing, the same screens open in your default browser instead.

**Windows silent install** (RMM or GPO): `PrintRelay-Connector-Setup.exe /VERYSILENT /SETUPCODE=PR1:…`. Virtual printers like "Microsoft Print to PDF" and OneNote are hidden.

**macOS:** builds aren't signed unless you add an Apple Developer ID, so the first launch shows a warning. Open **System Settings → Privacy & Security → Open Anyway** once. To sign and notarize automatically, add the `MACOS_*` / `APPLE_*` secrets listed in `connector/packaging/macos/build.sh`.

**Linux commands:** `sudo printrelay-connector setup PR1:…` · `sudo printrelay-connector status` · `printrelay-connector printers` · `journalctl -u printrelay-connector -f`

**Building the installers:** push a tag (`git tag v2.0.0 && git push --tags`) and `.github/workflows/release.yml` builds all four on GitHub's Windows, macOS (Apple Silicon and Intel), and Linux runners, then attaches them to a release. The web UI links to `…/releases/latest/download/<file>`. If the repo is private, set `CONNECTOR_DOWNLOADS_URL` on the server to wherever you host the files. You can also build locally with `connector/packaging/{windows/build.ps1, macos/build.sh, linux/build-deb.sh}`.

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

## Printing from iPhone (Shortcut share sheet)

iOS doesn't support PWA share targets, so use a Shortcut instead:

1. **Settings → API tokens → Create**, then copy the token.
2. In Shortcuts, create a new shortcut, turn on **Show in Share Sheet**, and set it to accept PDFs, images, and files.
3. Add a **Get Contents of URL** action:
   - URL: `https://print.strasserco.com/api/jobs`
   - Method: `POST`
   - Headers: `Authorization` = `Bearer pra_...`
   - Request Body: **Form**, with `file` = *Shortcut Input* (type File). Optional fields: `location` (for example `Office`), `printer` (a printer's name), `copies`, `sides` (`two-sided-long-edge`), and `color` (`monochrome`)
4. Optionally, add **Show Notification** with the result.

Share any PDF or photo to it, and it prints on your default printer. Make one copy per location ("Print at Office", "Print at Mom's") for one-tap targets.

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
