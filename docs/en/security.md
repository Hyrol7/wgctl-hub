# Architecture and security model

## Goals

1. A key opens **only** the sites and services explicitly given to it.
2. No general access to home networks, no access to routers, no client-to-client traffic.
3. Client internet traffic never goes through the VPS.
4. Nothing at home is exposed to the internet; nothing on the hub is exposed except SSH, WireGuard and (optionally) public sites via Cloudflare.
5. Losing the panel password, a phone or a backup file must not give away the network.

## Layers

| Layer | Enforcement |
|---|---|
| Client config | `AllowedIPs = 10.77.0.1/32`: the device routes only the hub's address into the tunnel. |
| Hub WireGuard | Each client peer has `AllowedIPs = <its /32>`; spoofed sources are dropped by WireGuard. |
| Hub firewall (nftables) | Input policy `drop`; `forward` policy `drop` — between peers and to home networks only what the rules of [networks](networks.md) allow. Clients may reach only TCP 80/443 on the hub and the TCP service ports allowed to them. |
| Caddy | Every site has an allow-list of client VPN addresses (`remote_ip`); other keys get a "no access" page. The panel host is allowed only for admin keys. On the VPN path `CF-Connecting-IP` and similar headers are removed, so a backend can trust them only from Cloudflare. With `wgctl cloudflare --aop on`, public sites accept only TLS connections with your zone's Cloudflare client certificate (Authenticated Origin Pulls, own CA in `/etc/wgctl/aop`). |
| Location router | Accepts from the tunnel only `src 10.77.0.1` to listed LAN ports; router management from the tunnel is dropped. |
| TCP services | `systemd-socket-proxyd` per service, `DynamicUser`, sandboxed, plus an nftables rule with the addresses of allowed keys, locations and checked devices. |
| systemd sandbox | Caddy (`caddy.service.d/hardening.conf`) may write only `/var/lib/caddy` and `/var/log/caddy`, keeps only the port and HTTP/3 capabilities and starts without `--environ`, so the Cloudflare token stays out of the journal. `wgctl-geo`, which downloads and parses files from the internet as root, may write only `/var/lib/wgctl`, `/var/log` and `/run`. The panel is fully confined (no sudo, no capabilities, `NoNewPrivileges`, read-only system, writes only `/etc/vpnadmin`, network only to localhost, a system call filter): see [The panel and wgctl-agent](#the-panel-and-wgctl-agent). The other timers are not sandboxed: they run `wgctl`, which has to change `/etc`. |

The hub itself reaches home services only through Caddy (sites) or a TCP proxy (services), and only to addresses inside a location's networks or a key's address. Its own management ports, loopback (except chosen ports for sites on the VPS) and link-local/metadata addresses are refused as backends.

## The web panel (vpnadmin)

- Runs as an unprivileged user `vpnadmin`, listens on `127.0.0.1:8090`; Caddy exposes it only to admin keys over the tunnel.
- Has no sudo. Every change goes to `wgctl-agent` (below), always with `--option=value` arguments, so form text can never become an option.
- Signing in depends on who stands behind the address the panel was opened from:

  | From | Quick way | Spare way |
  |---|---|---|
  | a WireGuard key with admin rights | passkey (Touch ID, iCloud Keychain, YubiKey) | login, password and TOTP / backup code |
  | a pinned [admin device of a location](locations.md) | passkey | login, password and TOTP / backup code |
  | the rest of a location that may open the panel | – | login, password and a passkey, TOTP or backup code |

  A TOTP code without the password never signs in: it can be phished, while a passkey does not work at any other address. If `wgctl` does not say who stands behind an address, the stricter way applies.
- The password is hashed with scrypt, checks are constant-time and the answer does not say what was wrong; a TOTP code is accepted once. 5 failures from an address block it for 15 minutes, further blocks in a row last 1 and 4 hours; a sign-in or a day without blocks starts over.
- Passkeys: discoverable credentials with `userVerification: required` (biometrics or the key's PIN), so a passkey alone is two factors. The RP ID is the panel's own domain, so a key never works on another site. The server checks the challenge (one use, 90 s, bound to the address), the origin, the RP ID hash, the UP and UV flags, the ES256 / EdDSA / RS256 signature (`python3-cryptography`) and the signature counter (a key whose counter goes back is refused as a clone; synced passkeys keep 0). Attestation is not requested. Without `python3-cryptography` the panel keeps working with password + TOTP and says so in Settings.
- Notifications: about every sign-in; a critical one about the first sign-in from a new address, a backup code, a password sign-in where a key was enough, and an attempt with the right password but a wrong code or key (the sign-in page does not say so). "Sign out everywhere" in Settings → *Sign in* ends all sessions. "Remember this device for 30 days" (1.10–1.16) is gone: old cookies give nothing.
- Sensitive actions (download a config, show a QR, grant admin, revoke, publish a site, change notification recipients, add or remove a sign-in key, longer sessions) need a **fresh code** or a **touch of a registered key**; either counts for 5 minutes; 5 wrong codes, failed touches or wrong current passwords end the session, also when sent all at once.
- Sessions: HttpOnly `__Host-` cookie, SameSite=Strict, at most 10 sessions; it works only from the VPN address of the sign-in, so a stolen cookie is useless on another device; a session opened with a key alone ends as soon as its address loses admin rights; changing the password or login and removing a sign-in key end the other sessions. Idle timeout (default 4 h) and maximum length (default 7 days) are set in Settings → *Sign in* and kept in `config.toml` as `[panel] session_idle_min` and `session_max_days` (`wgctl config --panel-idle MIN --panel-max DAYS`); allowed values: 30 min–24 h and 1–30 days.
- A session ends by itself, without a request from the browser: when its time is over and when the WireGuard tunnel was lost or made again. The hub checks every 10 s. A new address or port of the peer means a new connection (another network too), and a handshake older than 4 minutes means that the tunnel is down. For a device of a location it is the router's tunnel. An open tab, also in the background, goes to the sign-in page by itself; when the hub cannot be reached it removes the data from the screen. A minute before the end for inactivity it offers "Stay signed in". After signing in the same page opens; the return address can only be a page of the panel.
- CSRF token on every form plus an Origin/Sec-Fetch-Site check; strict CSP (no inline scripts), HSTS, COOP/CORP, `frame-ancestors 'none'`.
- Only the last `X-Forwarded-For` value is trusted, and only from Caddy on 127.0.0.1.
- Even a fully compromised panel stays limited: the agent runs only the commands and options the panel uses, and `wgctl` itself checks again that a call from the panel is one of them. `init`, `backup restore/init/verify`, `tcp setup`, `ssh`, `location adopt`, `panel`, `cloudflare`, `sso --backend`, `render` and `geo update` work only from an SSH terminal.
- After 20 failed sign-ins within 15 minutes from locations (addresses without a key or an admin device of their own) sign-in closes for all such addresses for a while. Admin keys and pinned admin devices are not affected, so nobody on a location's network can lock you out. Restarting `vpnadmin` over SSH lifts the blocks.

### Requests from the home page (wgctl-ask)

The home page is public, so what stands behind its forms is separate from the panel and from the agent and can do almost nothing:

- Caddy passes only `/ask` of the home page, only after the SSO sign-in, up to 6 KB, and sets `Remote-User` from the portal's answer. **`wgctl-ask`** listens on `/run/wgctl-ask.sock`, which only user `caddy` may open (0600). It checks that the form came from the same page (`Origin`), and leaves one small file in its spool.
- It runs as a user that exists only while it runs (`DynamicUser`), without network and capabilities, and may write only the spool. It cannot see `/etc/wgctl` or reach the agent.
- `wgctl request take` (root, started by `wgctl-ask.path`) treats the spool as untrusted: only small ordinary files are read, links are not followed, every field is checked again. A request only waits for an admin; even a fully compromised `wgctl-ask` can do no more than file requests, within the daily limits.
- Passwords go separately, through a spool in memory. `wgctl-ask` turns a new password into a PBKDF2 hash at once and passes on only the hash. `wgctl` takes it only with a live one-time link or with the right current password of that person, five attempts in 15 minutes.
- `/join/<token>` is open without signing in, because the person cannot sign in yet. The token has 256 random bits, the state of the hub keeps only its SHA-256, the link works once and for a day, Caddy does not log its address, and the visitor's `Remote-*` headers are removed. It passes through Cloudflare like everything on the home page.
- The home page and the "No access" pages have no scripts; the CSP of the home page allows forms only to itself.
- In the panel, access with the group `admin` needs a fresh code or a passkey. So do a new password or a password link for any SSO user, a new admin, making a user an admin and changing the Signal number of an admin: otherwise a panel left open would let somebody sign in to the sites as another person.

### The panel and wgctl-agent

Until 1.11 the panel ran `sudo wgctl` with any arguments, so its unit could not be sandboxed (`systemd-analyze security vpnadmin` ≈ 9.2) and a bug in its HTTP handling was a short step to root. Since 1.12:

- **`wgctl-agent`** (`wgctl-agent.socket` + `wgctl-agent.service`, root) listens on `/run/wgctl/agent.sock`, owner root, group `vpnadmin`, mode 0660. It reads one JSON request per connection, `{"argv": [...], "stdin": "...", "timeout": N}`, and answers `{"rc", "stdout", "stderr"}`.
- One request answers with a stream: `{"argv": ["live"]}` sends every second what changed in `wg show` (handshake time, bytes and address of each key and location, never a WireGuard key). It only reads, at most four streams; the panel keeps one for all open tabs, and only for those signed in.
- It checks the caller with `SO_PEERCRED`: only user `vpnadmin` (and root). Other users cannot even open the socket.
- It checks argv against a fixed **allow-list**: each command the panel uses, with exactly its options. Positional arguments may not start with `-`, an option given twice, an unknown or abbreviated option, a stray `--`, control characters, stdin for a command that does not read it are all refused and written to the journal (`journalctl -u wgctl-agent`). Limits: 1 MiB per request, 64 arguments, 16 requests at once, 10 s to send a request, up to 10 min per command (killed after that).
- The panel adds who acts: the login and the address. The agent accepts only letters, digits and a few signs there; it goes to the log alone and gives no rights. A captured panel process could name somebody else, but it cannot change or erase what is recorded.
- It runs `/usr/local/sbin/wgctl` with that argv as a child process, never a shell, with `WGCTL_CALLER=panel`; `wgctl` then validates every value as on the command line and applies its own panel limits.
- **`vpnadmin.service`** is confined: `NoNewPrivileges`, an empty `CapabilityBoundingSet`, `ProtectSystem=strict` with `ReadWritePaths=/etc/vpnadmin` only, `ProtectHome`, `PrivateTmp`, `PrivateDevices`, `PrivateUsers`, `ProtectKernel*`, `ProtectProc=invisible`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `IPAddressAllow=localhost`, `MemoryDenyWriteExecute`, `SystemCallFilter=@system-service` without `@privileged @resources`.

Threat model: an attacker who controls the panel process (after getting past the admin key, the password and the second factor, or through a bug) can do what the panel's buttons can do: issue and revoke keys, change sites and users. For 10 minutes they can also bring back a site that was just deleted, with the access it had, a public one included. They cannot run other commands as root, read the WireGuard keys in `/etc/wgctl`, change the firewall, SSH access, the SSO portal address or Cloudflare settings, write anywhere but `/etc/vpnadmin`, or open connections beyond localhost. The Log page and the agent's journal show what was done.

Check it on the hub:

```bash
systemd-analyze security vpnadmin            # about 1-2 (was 9.2 with sudo)
sudo ls /etc/sudoers.d/                      # no "vpnadmin"
systemctl status wgctl-agent.socket          # active (listening)
sudo journalctl -u wgctl-agent -n 20         # every call except plain successful reads: uid, command, result; refusals start with "refused"
sudo -u vpnadmin sudo -n /usr/local/sbin/wgctl list    # fails: the panel user has no sudo
wgctl-agent check sso --backend 127.0.0.1:1  # what the agent would say to the panel
```

Upgrading from 1.11 or older (`wgctl-update` or `install.sh --upgrade`) installs the agent, starts the socket, restarts the panel and removes `/etc/sudoers.d/vpnadmin`, with `visudo -c` before and after. `wgctl-update --rollback` to a version without the agent puts back the old panel unit and the sudo rule (saved during the update) and stops the agent.

### Updating from the panel

The panel can ask for an update, but not choose what is installed: `wgctl update start` accepts only the version that the hub itself
has just seen among the releases of the repository from `/etc/wgctl/config.toml`. The panel asks for a code or a key before that. A panel
that was broken into could therefore at most install an official newer release or return to the previous version. The update runs as a
separate systemd unit and puts the old version back if the new one does not work. The download is checked in the same way as with
`sudo wgctl-update`: HTTPS from GitHub and the version inside the archive; releases are not signed.

### Locked out of the panel

Every step runs over SSH on the hub and ends all panel sessions:

| Lost | Command |
|---|---|
| a passkey or YubiKey | sign in with login, password and code and remove the key in Settings → *Sign in*, or `sudo vpnadmin reset-keys` (removes all keys) |
| the phone with TOTP | sign in with a backup code or a passkey, or `sudo vpnadmin reset-totp` (new secret and new backup codes) |
| the password | `sudo vpnadmin passwd` |
| the login | `sudo vpnadmin login` |

Password + TOTP always stays available next to passkeys, so losing one factor never locks you out.

## SSH to the hub

After installation SSH on the VPS is open to the whole internet. `sudo wgctl ssh setup` (one-time) closes it and lets in only the addresses that may open the panel: keys with `--admin` and locations with `--panel on`. From then on the list follows itself: `wgctl set NAME --admin on|off` grants or removes both the panel and SSH.

- `wgctl ssh show` shows who may connect now.
- `wgctl ssh allow 192.168.40.0/24` adds an extra network. Private networks (a home LAN behind a location) are accepted only from the tunnel; a public address (a spare way in from a fixed IP) from any interface. `wgctl ssh deny` removes it.
- `sudo wgctl ssh off` makes SSH open to everyone again.

Lockout guards: `setup` refuses if no key has panel access or if the current SSH session comes from an address outside the list; `deny` will not remove the address you are connected from; if the last admin goes away, wgctl keeps the previous rules. Keep the VPS provider console at hand anyway.

## Monitoring

`wgctl monitor` (every minute) flags a key when it appears from a new country or a hosting/VPN provider, through Tor, with impossible travel speed, or with "double activity". Flags never block automatically; the admin decides (`trust` or `disable`). One case does: a key used by several devices at the same time is disabled, except for admin keys (`double_use` in `[policy]`). Geolocation uses local DB-IP Lite databases — no IP is sent to third parties.

## Secrets on the server

| File | Protection |
|---|---|
| `/etc/wireguard/wg0.conf`, `/etc/wgctl/` (client configs with private keys) | root only (600/700). Configs are kept so a lost QR can be shown again; `wgctl reissue` rotates a key. |
| `/etc/vpnadmin/auth.json` | user `vpnadmin`, 600; scrypt hash, TOTP secret, hashed backup codes, passkey public keys, addresses of earlier sign-ins. |
| `/etc/caddy/cloudflare.env` | root, 600; token limited to one zone's DNS (plus SSL and Certificates if AOP is used). |
| `/etc/wgctl/aop/ca.key` | root, 600; the CA for Authenticated Origin Pulls. The client certificate's key is uploaded to Cloudflare and not kept. |
| Backups | age-encrypted to a public key; the secret key is not on the server. |

## Hardening checklist

- SSH with keys only (`PasswordAuthentication no`) and only for admins: `sudo wgctl ssh setup`.
- `unattended-upgrades` on; reboot when the panel asks.
- Keep the backup secret key and the TOTP secret in a password manager, not on the VPS.
- Grant sites per key; use `*` (all sites) only for your own devices.
- Check the Log page after a "suspected" notification; use **Block**, not **It's me**, if unsure.

## Reporting a vulnerability

See [SECURITY.md](../../SECURITY.md).
