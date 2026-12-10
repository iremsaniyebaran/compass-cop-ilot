#!/bin/sh
# TLS certificate for nginx (docs/security.md S0.3). Runs from /docker-entrypoint.d before nginx starts.
# 1. A certificate mounted at /etc/nginx/certs-mounted (tls.crt + tls.key, e.g. from mkcert) is used as it is.
# 2. Otherwise a self-signed one is made for this container's life (the browser warns once; fine for a demo).
# Keys never go into the image or the repository.
set -e
mkdir -p /etc/nginx/certs
if [ -f /etc/nginx/certs-mounted/tls.crt ] && [ -f /etc/nginx/certs-mounted/tls.key ]; then
  cp /etc/nginx/certs-mounted/tls.crt /etc/nginx/certs-mounted/tls.key /etc/nginx/certs/
  echo "tls: using the mounted certificate"
else
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 \
    -subj "/CN=COP-ilot local" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
    -keyout /etc/nginx/certs/tls.key -out /etc/nginx/certs/tls.crt 2>/dev/null
  echo "tls: no certificate mounted, made a self-signed one (30 days)"
fi
chmod 600 /etc/nginx/certs/tls.key
