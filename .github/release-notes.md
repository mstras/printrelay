**PrintRelay 1.2 redesigns the web app as a departure board.** Every place and printer is on one board, the printer you pick is lit up in yellow, and statuses say plainly what will happen to your file.

![PrintRelay 1.2 web app on desktop and phone](https://raw.githubusercontent.com/mstras/printrelay/main/brand/renders/web-hero.png)

## What's new in 1.2.0

### 🚉 "Departure board" redesign
- **New look:** a navy shell, a transit-yellow highlight for the chosen printer and the Print button, and the Overpass typeface. Dark mode keeps the navy shell
- **Print page:** every place and printer is on one board (place, printer, status, address), with online places listed first. A **Ready to send** panel sums up the file, destination, copies, pages and printer status. On phones it becomes a bottom bar with the Print button
- **Live changes:** a printer that changes state is highlighted briefly and shows "was X, changed N s ago"
- **Other pages:** Jobs, Usage, Settings and sign-in now use the same design, with page titles, ruled sections, statuses spelled out in their own colour, and job buttons that stack on phones
- The design system is documented in [`DESIGN.md`](https://github.com/mstras/printrelay/blob/main/DESIGN.md)

### ✅ Status you can trust
- The Print page warns you when the chosen printer is **offline**, **missing** or **needs attention**, and says what will happen to the file
- A printer that's offline or needs attention is no longer picked automatically
- Sending to an offline place says **"Waiting for Mom's house"** instead of "Sent", and the button reads **"Queue for Mom's house"**
- Plain printer states (*Ready, Busy printing, Needs attention, Offline*) and job states (*Waiting, Sending, Printing, Done, Failed, Canceled*). Jobs waiting on an offline place say so
- Advanced options no longer reset when the printer list refreshes

### ♿ Keyboard and screen readers
- The file chooser is a real button: Tab to it, then press Enter or Space
- Printers are radio buttons grouped by location. Arrow keys move between them, and screen readers announce the location, printer, status and selection. A visible selection mark replaces the colour-only highlight
- Every field has a label, confirmations and errors are announced, and every control shows a visible focus ring
- Contrast fixes: active tab text is now 4.9:1, placeholders 4.5:1, and dark-mode button text 5.9:1. Offline printers are no longer faded
- The 15-second printer refresh only redraws when something changed, and it keeps your keyboard focus in place

### 🛠 Other changes
- The README has new screenshots of the web app

## Downloads

**Phone apps** (unchanged since 1.1 apart from the version number)

| Platform | Get it | Notes |
|---|---|---|
| Android 8+ | `PrintRelay-Android.apk` (below) | Allow installs from your browser or Files app when asked |
| iPhone / iPad (iOS 17+) | TestFlight (ask your admin for an invite) | Then scan the QR code from Settings → Phones & tablets |

**Connectors** (install one at each location; unchanged since 1.0 apart from the version number)

| Platform | File | Notes |
|---|---|---|
| Windows 10/11 | `PrintRelay-Connector-Setup.exe` | Silent install: `/VERYSILENT /SETUPCODE=PR1:…` |
| macOS (M1 and newer) | `PrintRelay-Connector-macOS-AppleSilicon.dmg` | First launch: System Settings → Privacy & Security → Open Anyway |
| macOS (Intel) | `PrintRelay-Connector-macOS-Intel.dmg` | Same as above |
| Debian / Ubuntu / Raspberry Pi OS | `printrelay-connector_<version>_all.deb` | `sudo apt install ./…deb && sudo printrelay-connector setup PR1:…` |

**Server (Docker)**

```
ghcr.io/mstras/printrelay-server:<version>
ghcr.io/mstras/printrelay-connector:<version>   # optional Docker connector
```

## Upgrading
- **Server:** pull the new image and restart. This release only changes the web app, so there's no database change and nothing to configure
- **Connectors and phone apps:** no update needed

## Known limitations
- The desktop connector window and the phone apps still use the earlier blue look. Bringing them onto the departure board is next
- The phone apps are distributed outside the stores: a direct APK on Android and TestFlight on iPhone
- The macOS connector isn't signed with a Developer ID, so first launch needs "Open Anyway", and Windows may show a SmartScreen prompt
