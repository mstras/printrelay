FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# cups-client: lp/lpstat/cancel for talking to a host CUPS.
# cups: only used when EMBEDDED_CUPS=true (network IPP printers, no host CUPS needed).
RUN apt-get update \
 && apt-get install -y --no-install-recommends cups cups-client cups-bsd cups-filters ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY printrelay_connector ./printrelay_connector
COPY connector.py entrypoint.sh ./
RUN chmod +x entrypoint.sh
ENTRYPOINT ["/app/entrypoint.sh"]
