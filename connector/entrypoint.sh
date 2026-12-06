#!/bin/sh
# Two modes:
#   default        → talk to the host's CUPS via CUPS_SERVER (socket or host:631)
#   EMBEDDED_CUPS  → run CUPS inside this container and add driverless IPP printers
#                    from PRINTERS="Office=ipp://192.168.50.40/ipp/print;Label=ipp://..."
set -e

if [ "${EMBEDDED_CUPS:-false}" = "true" ]; then
  unset CUPS_SERVER
  mkdir -p /run/cups
  cupsd
  i=0
  while [ ! -S /run/cups/cups.sock ] && [ $i -lt 40 ]; do sleep 0.25; i=$((i+1)); done

  echo "${PRINTERS:-}" | tr ';' '\n' | while IFS='=' read -r name uri; do
    name=$(echo "$name" | tr -d ' ')
    [ -z "$name" ] || [ -z "$uri" ] && continue
    if lpstat -p "$name" >/dev/null 2>&1; then
      echo "printer $name already configured"
      continue
    fi
    n=0
    until lpadmin -p "$name" -E -v "$uri" -m everywhere -D "$name"; do
      n=$((n+1))
      if [ $n -ge 5 ]; then echo "WARN: could not add $name ($uri) — is it reachable and IPP Everywhere/AirPrint capable?"; break; fi
      sleep 5
    done
  done

  if [ -n "${DEFAULT_PRINTER:-}" ]; then lpadmin -d "$DEFAULT_PRINTER" || true; fi
fi

exec python3 /app/connector.py run
