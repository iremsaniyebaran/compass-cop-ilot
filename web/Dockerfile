# COP-ilot web app (feature 21): build with Vite, serve the static files with nginx.
# nginx also forwards /api and /ws to the API container, so the browser talks to one origin (no CORS needed).
# TLS 1.3 with the hybrid post-quantum key exchange X25519MLKEM768 (docs/security.md S0.3).
# Node 24: the long-term-support line the team and CI build with (25 is a short-lived release)
FROM node:24-alpine@sha256:0b019592717d952c939500c73f855a8441f7b6d0b9ad4b4cdcaf086c7de477c4 AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# images pinned by digest (docs/security.md S1.5); Dependabot proposes updates
FROM nginx:1.29-alpine@sha256:5616878291a2eed594aee8db4dade5878cf7edcb475e59193904b198d9b830de
# X25519MLKEM768 needs OpenSSL >= 3.5: stop the build here rather than serve without it.
RUN apk add --no-cache openssl \
 && v="$(openssl version | awk '{print $2}')" && echo "OpenSSL $v" \
 && case "$v" in 0.*|1.*|3.0.*|3.1.*|3.2.*|3.3.*|3.4.*) echo "OpenSSL >= 3.5 needed for X25519MLKEM768, got $v"; exit 1;; esac
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY deploy/security-headers.conf deploy/api-proxy.conf /etc/nginx/snippets/
COPY deploy/10-tls-cert.sh /docker-entrypoint.d/10-tls-cert.sh
RUN chmod +x /docker-entrypoint.d/10-tls-cert.sh && rm -f /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
ENV HTTPS_PORT=8443
EXPOSE 80 443
