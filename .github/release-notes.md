**PrintRelay 1.1 adds iPhone and Android apps.** You can now print to any of your printers, at any location, straight from your phone's share sheet. On Android, your printers also appear in every app's own Print menu.

## What's new in 1.1.0

### 📱 iPhone and iPad app (iOS 17+)
- **Share sheet:** tap Share → **PrintRelay** in Files, Photos, Mail, Safari, Office apps or anywhere else. Pick a printer and print without opening the app
- **Shortcuts:** a new **Print with PrintRelay** action takes one or more files, a printer (searchable, or your default), copies, two-sided, color and pages, and returns the job IDs. A second action, **Get PrintRelay Job Status**, lets a shortcut follow a job. Siri understands "Print with PrintRelay"
- **One-tap printer buttons in the share sheet:** make a shortcut with *Show in Share Sheet* turned on, add *Print with PrintRelay* and choose a printer. You'll get a share-sheet button like "Print at the office"
- In-app tabs: **Printers** (grouped by location, live status, set your default), **Print**, **Jobs** (live status, cancel, reprint) and **Settings**
- HEIC photos are converted to JPEG automatically. Your sign-in is kept in the iOS Keychain

### 🤖 Android app (Android 8+)
- **Share sheet:** Share → **PrintRelay** from any app. Your default and recent printers also appear as one-tap targets at the top of the share sheet and when you long-press the app icon
- **System printing:** turn on the PrintRelay print service once, and your PrintRelay printers show up in the **Print** menu of Chrome, Gmail, Google Photos, Docs and every other app
- The same Printers, Print, Jobs and Settings tabs as iOS. Your sign-in is encrypted with the Android Keystore

### 🔑 Phone sign-in
- In the web app, go to **Settings → Phones & tablets → Connect a phone** and scan the QR code with the phone's camera. The code works once and expires after 10 minutes. You can also type the code, or sign in with your username and password
- Each phone gets its own token, such as "iPhone app · Michael's iPhone". Revoke it in Settings → API tokens, or sign out in the app
- New API endpoints: `POST /api/auth/token`, `DELETE /api/auth/token`, `POST /api/pair` and `POST /api/auth/pair`

### 🛠 Other changes
- Releases now include `PrintRelay-Android.apk`, and CI builds the iOS app (and uploads it to TestFlight when App Store Connect credentials are configured)
- Fixed a `.gitignore` rule that hid any folder named `data`

## Downloads

**Phone apps**

| Platform | Get it | Notes |
|---|---|---|
| Android 8+ | `PrintRelay-Android.apk` (below) | Allow installs from your browser or Files app when asked |
| iPhone / iPad (iOS 17+) | TestFlight (ask your admin for an invite) | Then scan the QR code from Settings → Phones & tablets |

**Connectors** (install one at each location; they're unchanged from 1.0 apart from the version number)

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
- **Server:** pull the new image and restart. The database updates itself on startup, and nothing needs configuring
- **Connectors:** no update needed. Your existing 1.0 connectors keep working with 1.1
- To offer the iPhone app's TestFlight link in the web app, set `IOS_APP_URL` on the server

## Known limitations
- The phone apps haven't been through App Store or Play Store review. Android is a direct APK download and iPhone is TestFlight only
- If the Android APK was built without the signing-key secrets configured, later versions won't install over it. Uninstall first, or configure the keystore secrets before you share the APK
- The macOS connector isn't signed with a Developer ID, so first launch needs "Open Anyway", and Windows may show a SmartScreen prompt
- iOS can't add third-party printers to its own Print menu, so on iPhone use the share sheet or Shortcuts. A server-side AirPrint endpoint is still on the list
