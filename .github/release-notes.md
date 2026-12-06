Self-hosted remote printing — a Google Cloud Print replacement. Run the server in Docker, install a connector at each location, and print to any of your printers from anywhere.

## Downloads — connector (one per location)

| Platform | File | Notes |
|---|---|---|
| Windows 10/11 | `PrintRelay-Connector-Setup.exe` | Per-user install, no admin rights. Silent: `/VERYSILENT /SETUPCODE=PR1:…` |
| macOS (M1 and newer) | `PrintRelay-Connector-macOS-AppleSilicon.dmg` | First launch: System Settings → Privacy & Security → Open Anyway |
| macOS (Intel) | `PrintRelay-Connector-macOS-Intel.dmg` | Same as above |
| Debian / Ubuntu / Raspberry Pi OS | `printrelay-connector_<version>_all.deb` | `sudo apt install ./…deb && sudo printrelay-connector setup PR1:…` |

## Server (Docker)

```
ghcr.io/mstras/printrelay-server:<version>
ghcr.io/mstras/printrelay-connector:<version>   # optional Docker connector
```

See the [README](https://github.com/mstras/printrelay#readme) for the compose file and setup.
