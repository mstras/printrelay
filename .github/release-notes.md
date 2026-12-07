**PrintRelay is a self-hosted replacement for Google Cloud Print.** The server runs in Docker. You install a small connector at each location, and then you can print to any of your printers from a phone, a laptop or a script, wherever you are. Connectors only make outbound connections, so there's nothing to port-forward.

## What's in 1.0.0

**Printing from anywhere**
- Web app, installable on phones as a PWA: upload or paste a file, pick a printer, choose copies, pages, two-sided, color, paper size, orientation and fit-to-page, plus each printer's own driver options
- Android share sheet, an iPhone Shortcut recipe, and a REST API with per-person API tokens
- Office files (.docx, .xlsx, .pptx…) print through an optional Gotenberg sidecar
- Live job status with cancel (it reaches the printer in about 2 seconds), reprint and view

**Locations and people**
- Any number of locations (office, home, family…), each with live printer status and its own connector
- Admin and member accounts. A location can be open to everyone or restricted to people you choose
- Members only see their own jobs. Admins see everything, set a company-wide default printer, and can rename or hide printers
- Usage reports by person, location or printer, with page counts and a CSV export

**Connectors**
- **Windows**: per-user installer (no admin rights needed) that prints through the Windows spooler. Supports silent install for IT
- **macOS**: menu-bar app for Apple Silicon and Intel Macs that prints through the Mac's built-in printing (CUPS)
- **Linux**: `.deb` that runs as a locked-down system service
- **Docker**: uses the host's printers, or adds AirPrint/IPP network printers directly with no drivers needed
- Setup at each location is one paste: a **setup code** from Settings → Locations
- **Desktop app on Windows and macOS**: a window with *This computer* (choose which printers to share), *My printers* (every printer on your account, at every location), *Print a file*, *Jobs* and *Settings*. Closing or minimizing it sends it to the tray or menu bar, where it keeps printing

## Downloads: connectors (install one per location)

| Platform | File | Notes |
|---|---|---|
| Windows 10/11 | `PrintRelay-Connector-Setup.exe` | Silent install: `/VERYSILENT /SETUPCODE=PR1:…` |
| macOS (M1 and newer) | `PrintRelay-Connector-macOS-AppleSilicon.dmg` | First launch: System Settings → Privacy & Security → Open Anyway |
| macOS (Intel) | `PrintRelay-Connector-macOS-Intel.dmg` | Same as above |
| Debian / Ubuntu / Raspberry Pi OS | `printrelay-connector_<version>_all.deb` | `sudo apt install ./…deb && sudo printrelay-connector setup PR1:…` |

## Phone apps

| Platform | Get it | Notes |
|---|---|---|
| Android 8+ | `PrintRelay-Android.apk` (below) | Share → PrintRelay from any app, plus a system print service so PrintRelay printers appear in every app's Print menu |
| iPhone / iPad (iOS 17+) | TestFlight (ask your admin) | Share sheet extension and a **Print with PrintRelay** action for Shortcuts |

To sign in, open Settings → Phones & tablets → **Connect a phone** in the web app and scan the QR code.

## Server (Docker)

```
ghcr.io/mstras/printrelay-server:<version>
ghcr.io/mstras/printrelay-connector:<version>   # optional Docker connector
```

The [README](https://github.com/mstras/printrelay#readme) has the compose file and setup steps.

## Known limitations
- The macOS app isn't signed with an Apple Developer ID yet, so first launch needs "Open Anyway". Windows may show a SmartScreen prompt for the same reason
- The Windows and Mac connectors run while someone is signed in. For printers that must work with nobody signed in, use the Linux `.deb` or Docker
- On Windows, a job counts as done once it leaves the Windows print queue. PostScript files aren't supported on Windows connectors, so send PDFs
- Older Windows 10 PCs without the WebView2 component open the desktop app in the default browser instead of its own window
- There's no AirPrint/IPP endpoint on the server yet, so devices can't add PrintRelay as a native printer
- Sign-in is username and password only. There's no Google Workspace sign-in yet
