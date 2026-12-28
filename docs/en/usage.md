# Everyday use

Everything can be done in the panel (`https://vpnadmin.<domain>`, admin keys only) or with `sudo wgctl …` over SSH. The panel calls the same commands.

## Keys

![WG keys page](../img/keys.png)

A key is one WireGuard config for one device. Names: lowercase Latin letters, digits, hyphens and `_`, up to 31 characters (`iphone-olena`, `macbook_m2`).

**Roles.** Every key has a role, and the role decides its address:

| Role | Addresses (default) | For |
|---|---|---|
| `admin` | `.10–.19` | your own devices: the panel, SSH to the VPS (`wgctl ssh`), may have `*` (all sites) |
| `server` | `.20–.50` | a device that hosts sites; no auto-revoke |
| `client` | `.51–.250` | a person or someone else's computer, guests; an explicit site list only |

Ranges are changed in the panel (Settings → *Keys* → *Address ranges*) or with `sudo wgctl config --ranges "admin=10-19,60-69 client=70-250"`. A role, or locations, may have several ranges separated by commas; they can't overlap and stay within the numbers the firewall lets in (2–250 by default). To raise the limit, up to 254, change `clients_to` in `/etc/wgctl/config.toml` and the last number of `define VPN_CLIENTS` in `/etc/nftables.conf` to the same value, then run `sudo nft -c -f /etc/nftables.conf && sudo nft -f /etc/nftables.conf`, `sudo wgctl render` and `sudo systemctl restart vpnadmin`. They are written to the `[addresses]` section of `config.toml`; the older `[roles]` section counts while there is none. Existing keys and locations keep their addresses. A new key gets the first free address of its range; another number can be chosen in the panel form or with `--ip N`. `wgctl addresses` shows the numbers taken and free. A deleted key frees its number at once, a disabled one keeps it. A number that a site or a service still points to is not given to a new key until they are changed. The address of a key is changed on both sides: the number in the panel (or `wgctl move`) and the `Address` line on the device. While only one side is changed, WireGuard on the hub drops everything the device sends and the panel says "waits for its new address". The WG keys page has a table for every role, and on the map the role is the colour and the sign of a device; the ring around it means it is connected. Keys created before roles get one automatically: admin if they had panel access, server if a site or TCP service lives on them, client otherwise.

```bash
sudo wgctl add iphone-olena --sites nas,photos --phone +15551234567 --qr
sudo wgctl add macbook_m2 --admin --sites '*'     # admin: all sites, including future ones
sudo wgctl add pi-bot --role server              # server: address from .20–.50
sudo wgctl add anna --hours 4 --sites photos     # guest key, revoked automatically in 4 h
sudo wgctl list                                  # --all also shows revoked keys
sudo wgctl show iphone-olena
```

| Command | What it does |
|---|---|
| `wgctl conf NAME` / `wgctl qr NAME` | print the saved config / QR again |
| `wgctl grant NAME site…` / `wgctl deny NAME site…` | add or remove sites; for a key with `*` (all sites) `deny` closes just that site, new sites still come automatically |
| `wgctl set NAME --sites nas,photos` | replace the site list (`*` = all, `none`) |
| `wgctl set NAME --expires 2026-12-31` | expiry date; the key is disabled after it |
| `wgctl extend NAME` | restart the 60-day inactivity countdown; for a guest: `--hours 2` |
| `wgctl disable NAME` / `enable` | temporarily off; the device sees an "Access disabled" page |
| `wgctl reissue NAME` | new keys; the old config stops working (key rotation) |
| `wgctl revoke NAME` | permanently remove the key |
| `wgctl set NAME --admin on` | the key may open the panel (permanent keys only); the same as the admin role |
| `wgctl set NAME --role server` | change the role (the address stays; if the key has `*`, add `--sites …`) |
| `wgctl move NAME [--ip N]` | a new address in the role's range; sites and TCP services on the device move along. The device needs the new `Address` line in its config |
| `wgctl rename NAME NEW` | rename; keys, address and config stay, nothing changes on the device |

**Auto-revoke.** A key that has not connected for 60 days (`policy.inactive_days`) is revoked; the user and admins get a warning 7 days before. Turn it off per key with `--no-autorevoke` or `--autorevoke off`.

**The hub's name** (menu, browser tab, sign-in page, SSO home page, notifications): Settings → *General*, or `sudo wgctl config --brand "My VPN"`; after the command restart the panel: `sudo systemctl restart vpnadmin`.

**Key rotation.** After `rotate_days` (default 180) the panel marks the key "time to rotate the key" and a reminder is sent. Change the period: `sudo wgctl config --rotate-days 90` (0 = off).

## Sites

```bash
sudo wgctl site add nas http://192.168.1.10:5000
sudo wgctl site add pve https://192.168.1.11:8006 --insecure        # self-signed backend certificate
sudo wgctl site add ha http://192.168.1.12:8123 --upstream-host     # backend expects its own Host header
sudo wgctl site check http://192.168.1.10:5000                      # does it answer? nothing is saved
sudo wgctl site list
sudo wgctl site set nas --backend http://192.168.1.10:5001
sudo wgctl site rm nas
sudo wgctl site restore nas            # bring it back within 10 min, with its access
```

The site is `https://nas.<domain>`. A backend is always an IPv4 address (no host names, so DNS tricks cannot point a site somewhere else; the exception is an [external backend](#external-backend)): inside a location's networks, a device with a key, or the VPS itself (`http://127.0.0.1:3000`). Sites on the VPS itself need no location: on the overview map they have their own card "This VPS". On the VPS only ports from 1024 are allowed, except Caddy's admin API (2019), the panel (8090) and the TCP service ports (2201–2999).

![Sites page](../img/sites.png)

The Sites page has a table for every place: a location, a device, the VPS, the internet. In the form of a new site choose the place and type the address; the panel says at once whether it answers.

A key without access to a site sees a friendly "no access" page; a site whose backend is down shows "Site temporarily unavailable". While the SSO main page is on, these pages have a button to it.

### External backend

A server without its own internet exit (or one that should reach the internet only through the hub) can call an external API through a hub site:

```bash
sudo wgctl site add ext-api https://api.example.net --external
sudo wgctl grant server1 ext-api      # explicit only: "all sites" never includes external sites
```

From `server1`, `https://ext-api.<domain>` then leads to `https://api.example.net`. So that this never becomes an open proxy, such a site:

- is a host name and `https` only; the backend certificate is always verified (`--insecure` is refused), so DNS cannot point the site at the VPS itself or into a network;
- always sends the backend its own address as `Host`;
- drops `X-Forwarded-For`, `X-Forwarded-Host`, `X-Forwarded-Proto` and the Cloudflare headers: the external service sees only the VPS address, not the key's tunnel address;
- never becomes public and is not part of "all sites": only an explicit `wgctl grant` opens it;
- is created on the command line only; the panel shows and edits it like any other site.

### Public sites

A site can also be published to the internet through Cloudflare (proxied, so the VPS address stays behind Cloudflare and only Cloudflare can reach port 443):

```bash
sudo wgctl cloudflare --zone <Zone ID>
sudo wgctl site set blog --public on        # creates a proxied DNS record name.<domain> -> VPS
sudo wgctl site set blog --public off       # removes it; VPN only again
```

To keep secrets in URLs (webhook paths, tokens in the query) out of `/var/log/caddy/wgctl-access.log` (works for VPN-only and public sites): `sudo wgctl site set blog --log hide-path` logs only the first path segment (`/hook/[hidden]`); `--log off` stops logging the site. `--log-skip /s,/health` skips only these paths (Caddy path patterns, `/static/*` works too; `none` clears). Headers `Authorization` and `Cookie` are never written to the log.

To publish only part of a service, `sudo wgctl site set api --paths "/api/*,/hook/*"`: only these paths (Caddy path patterns) reach the backend, on the public and the VPN path; everything else gets the hub's 404 page and never leaves the VPS. `--paths none` forwards the whole site again. On such a site a path with `..`, `;` or a backslash is refused outright (a backend must not be able to read `/api/..;/x` as `/x`), so do not use `--paths` for a service that needs a semicolon in the path. The panel has the same field on the site page.

Everyone on the internet can open a public site, so publish only what is meant to be public and protected by its own login.

The firewall already lets only Cloudflare addresses reach 443, but any Cloudflare customer could point a proxied record of their own at the VPS. **Authenticated Origin Pulls** closes that: Cloudflare then presents a client certificate that only your zone has, signed by a CA that only the hub has, and Caddy refuses public-site connections without it. The VPN path is not affected.

```bash
sudo wgctl cloudflare --aop on      # creates the CA, uploads the certificate, turns AOP on, checks a public site
sudo wgctl cloudflare               # shows the state and when the certificate expires (2 years)
sudo wgctl cloudflare --aop renew   # new certificate from the same CA; the daily report reminds you 30 days ahead
sudo wgctl cloudflare --aop off
```

The Cloudflare token needs one more permission for this: **Zone → SSL and Certificates → Edit**. If a public site stops answering through Cloudflare after `--aop on`, wgctl puts Caddy back the way it was.

## Access page in the panel

![Access page](../img/access.png)

**Access** in the panel menu shows who may open what. It is the only page where the access of a key, a location or a user is changed; the other pages show it and link here. It has three tabs:

- **Keys and locations**: a table of keys, locations and their devices against sites and TCP services. A click on a cell gives or takes away access. A device of a location gets a service only after its address is checked. "Auto" is given by itself (a public site is open to everyone, every admin key reaches a service with "SSH for admins"); point at it to see why. A key with "all sites" has a lock in its cells: a click closes just that site, a second click opens it again.
- **SSO users**: users, SSO groups and "Everyone who signed in" against the sites with SSO. A click on a cell offers *none*, *as in the profile* or *own groups*: one group or several that this site receives. A grey cell means the access comes from a group or from "Everyone who signed in".
- **Check access**: a user, a device (a key or "from the internet") and a site give the answer step by step: the network, the SSO groups, and whether the key belongs to the user.

The search finds a key, a user or a site. On a phone the tables become lists.

Changes add up in a bar at the bottom, and **Apply** sends them together to `wgctl access apply`: everything is checked first, then Caddy reloads once; one wrong value and nothing changes. A code or a passkey is needed when the group `admin` is given or a site opens wider, as with making a site public. Without JavaScript the tables are ordinary forms with the same button.

## Monitoring and security signals

`wgctl-monitor.timer` runs `wgctl monitor` every minute. It records connections and traffic, checks sites and services, and raises events:

- a key connects from a **new country** or a hosting/VPN provider, through **Tor**, or with an **impossible travel** speed between two places — the key is marked *suspected*;
- **double activity** (the same key changing addresses often);
- **one key on several devices**: the connection jumps between the same places and comes back, also when only the port differs (two computers behind one router). The hub keeps one endpoint per key, so such devices only break each other's connection. The key is **disabled** and you get a notification; an admin key is only flagged. `double_use = "flag"` in `[policy]` of `config.toml` flags all keys instead;
- a location is offline for more than 10 minutes, a backend or TCP service stops answering;
- expiry, auto-revoke and guest-time warnings; certificate expiry; disk, updates, backups.

`wgctl trust NAME` ("it's me") trusts the country and provider the key was flagged for and clears the flag: moving between that network and the usual one (a spare satellite line, for example) is no longer suspicious. `wgctl clear NAME` only removes the flag, so it comes back next time; `wgctl disable NAME --reason suspicious` blocks it.

## Activity: who opens what

![Activity page](../img/activity.png)

The **Activity** page counts requests to your sites from Caddy's access log: by day, week, month, 90 days or year, by key, SSO account, site and place.
Keys (with locations and their devices) and SSO accounts are counted apart: a key has everything that was opened from the device, an account
only what was opened after signing in, so a request made signed in is in both lists and once in the totals. Services (SSH, RDP, databases)
are not counted. The hub keeps the site, the key, the account, the number of requests, refusals and bytes by hour (90 days) and by day (a year). It does
not keep the addresses of pages. The same data in the terminal: `sudo wgctl activity --range 7d --json`.

## Log, visits and charts

```bash
sudo wgctl log -n 50 --cat security
sudo wgctl log --client c/iphone-olena --from 2026-12-01 --to 2026-12-07
sudo wgctl log --ip 10.77.0.51 --level warning --find site --page 2
sudo wgctl visits --days 7               # requests per site and key, daily totals (from Caddy's access log)
sudo wgctl history on:iphone-olena,up:nas --range 7d
sudo wgctl server                        # disk, memory, updates, services, certificate, backups
sudo wgctl status
```

The log records everything that happens on the hub and who did it:

- **the admin**: every change from the panel or SSH with its command, failed ones too; panel sign-ins and sign-outs; who looked at a config;
- **devices**: connections, a change of network, private sites opened (one event per visit, not per request), refused access;
- **SSO users**: passed and failed checks of a password, a code or a passkey;
- **the hub**: restarts of the VPS, updates of wgctl, failures, automatic shut-offs; SSH sign-ins to the VPS, and failed attempts as one total an hour.

Phone numbers, e-mail and secret paths do not get into the recorded commands. The Log page filters by key, site, user, dates, IP and importance, searches, and downloads CSV (up to 5000 events). Events are kept for 365 days (`journal_days` in `[policy]`), at most 300 thousand. The database `/var/lib/wgctl/journal.db` is not in the backup; the text log `/var/log/wgctl.log` stays.

The panel shows charts of the same data on the pages of a key, a site and a location, and the state of the VPS in Settings → *Server*. History is kept for 90 days.
