#!/usr/bin/env bash
# Render a demo hub and check the result with a real Caddy binary (with the Cloudflare module).
set -euo pipefail
CADDY=${1:?path to caddy}
REPO=$(cd "$(dirname "$0")/.." && pwd)
R=$(mktemp -d)
mkdir -p "$R"/etc/{wgctl,caddy,wireguard,nftables.d} "$R"/var/lib/wgctl "$R"/var/log "$R"/run
printf 'hdr\n' > "$R/dump"
export PATH="$REPO/tests/bin:$PATH" WGCTL_ROOT="$R" WGCTL_DRY=1 WGCTL_SRV_PUB=SRVPUB= WGCTL_DUMP="$R/dump" \
       WGCTL_NO_PROBE=1 WGCTL_SHARE="$REPO/share" WGCTL_CONFIG="$R/etc/wgctl/config.toml" HOME="$R"
w() { python3 -I "$REPO/src/wgctl" "$@"; }
w init --yes --domain example.org --public-ip 198.51.100.7 --language en --timezone UTC >/dev/null
w location add home --networks 192.168.1.0/24 >/dev/null
w site add nas http://192.168.1.10:5000 >/dev/null
# a device of the location: its own address in the site lists, and the page that shows which address the hub sees
w location device-add home laptop --ip 192.168.1.20 --sites nas --pinned >/dev/null
grep -q 'remote_ip 192.168.1.20' "$R/etc/caddy/wgctl.caddy"
w site add pve https://192.168.1.11:8006 >/dev/null
w add phone --sites nas,pve --admin >/dev/null
# an external backend (VPN only): a host name, Host and X-Forwarded-* rewritten
w site add api https://api.example.net --external >/dev/null
w grant phone api >/dev/null
grep -q "header_up -X-Forwarded-For" "$R/etc/caddy/wgctl.caddy"
w panel on >/dev/null
# a public site with Authenticated Origin Pulls (Cloudflare API faked): client_auth with our CA
w cloudflare --zone 0123456789abcdef0123456789abcdef >/dev/null
WGCTL_CF_FAKE=1 w site add hook http://127.0.0.1:8787 >/dev/null
WGCTL_CF_FAKE=1 w site set hook --public on >/dev/null
WGCTL_CF_FAKE=1 w cloudflare --aop on >/dev/null
# --paths: only these paths go to the backend (public and VPN path), the rest is 404 at the hub
WGCTL_CF_FAKE=1 w site set hook --paths "/hook/*,/health" >/dev/null
w site set nas --paths "/api/*" >/dev/null
grep -q '@paths_hook path /hook/\* /health' "$R/etc/caddy/wgctl.caddy"
grep -q '@trav_hook path_regexp' "$R/etc/caddy/wgctl.caddy"
# --sso: forward_auth to the portal on the VPS, on the VPN path and on a public site with --paths
w site add auth http://127.0.0.1:9091 >/dev/null
w site set nas --sso on >/dev/null
WGCTL_CF_FAKE=1 w site set hook --sso on >/dev/null
grep -q 'forward_auth 127.0.0.1:9091' "$R/etc/caddy/wgctl.caddy"
# SSO users and allow lists (checked by Caddy after sign-in), and the personal portal page on the domain itself
w sso user add anna --groups team >/dev/null
w site set nas --sso-allow "anna,group:team" >/dev/null
grep -q '@sso_ok_nas vars wgctl_ok yes' "$R/etc/caddy/wgctl.caddy"
# per-site roles and groups: Caddy rewrites Remote-Groups after forward_auth (users, groups, "as in the profile")
w sso user add bob --role viewer >/dev/null
w site set nas --sso-roles admin,user --sso-groups editors >/dev/null
w site grant nas anna --role admin --groups editors >/dev/null
w site grant nas group:ops --role profile >/dev/null
WGCTL_CF_FAKE=1 w site grant hook '*' --role user >/dev/null
grep -q 'request_header @sso_u_nas_2 Remote-Groups "admin,editors"' "$R/etc/caddy/wgctl.caddy"
printf '{"sites": {"pve": {"grant": {"bob": {"role": "viewer"}}}}, "keys": {"phone": {"owners": ["anna", "bob"]}}}' | w access apply >/dev/null
w site set pve --sso on >/dev/null
WGCTL_CF_FAKE=1 w sso portal on >/dev/null
grep -q 'header_up Cookie "(^|; \*)(authelia_session)=' "$R/etc/caddy/wgctl.caddy"
# an application linked to a site with groups of its own: Caddy swaps the scope in its request
w sso oidc on >/dev/null
w sso oidc client add grafana --redirect https://grafana.example.net/cb --site nas >/dev/null
w grant phone auth >/dev/null
WGCTL_CADDY_BIN="$CADDY" w render >/dev/null
grep -q 'uri @oidc_auth query scope' "$R/etc/caddy/wgctl.caddy"
grep -q '^example.org {' "$R/etc/caddy/wgctl.caddy"
grep -q "trust_pool file $R/etc/caddy/wgctl-aop-ca.pem" "$R/etc/caddy/wgctl.caddy"
CF_API_TOKEN=dummyTokenForValidationOnly0123456789abc "$CADDY" validate --adapter caddyfile --config "$R/etc/caddy/Caddyfile"
echo "Caddyfile OK"
