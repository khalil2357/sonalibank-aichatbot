#!/usr/bin/env bash
# Self-signed certificate for local testing ONLY. Production uses a certificate issued for the real host name.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p docker/nginx/certs
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
  -keyout docker/nginx/certs/privkey.pem -out docker/nginx/certs/fullchain.pem 2>/dev/null
chmod 644 docker/nginx/certs/fullchain.pem docker/nginx/certs/privkey.pem  # readable by the unprivileged nginx user (dev only)
echo "wrote docker/nginx/certs/{fullchain,privkey}.pem (self-signed, 30 days)"
