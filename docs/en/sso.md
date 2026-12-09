# Single sign-on (SSO)

A site with `--sso on` opens only after signing in through the SSO portal: Caddy asks the portal before every request (`forward_auth`), and whoever has not signed in is sent to its login page. One sign-in covers all such sites of the domain. It is an extra layer on top of access by WireGuard key: for a VPN site a person still needs a key with access to it.

wgctl only configures Caddy. The portal itself is installed separately; the steps below are for [Authelia](https://www.authelia.com/): a single Go program that takes about 30–60 MB of memory on the VPS, with password + TOTP or passkey sign-in.

## What wgctl does

- `sudo wgctl site set NAS --sso on|off` turns the check on or off for a site, on the VPN path and on the public one (with `--paths` the check sits inside the allowed paths).
- Before the check Caddy removes `Remote-User`, `Remote-Groups`, `Remote-Email`, `Remote-Name` from the request; after sign-in only the portal sets them. The backend can trust them to know who came.
- `sudo wgctl sso` shows the portal address and the sites with SSO; `sudo wgctl sso --backend 127.0.0.1:9091` changes the address. The portal must run on the VPS itself (`127.0.0.1`).
- A site with an external backend (`--external`) and the portal's own site cannot be put behind SSO.

## Installing Authelia

1. Package:

   ```sh
   sudo curl -fsSL https://www.authelia.com/keys/authelia-security.gpg -o /usr/share/keyrings/authelia-security.gpg
   echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/authelia-security.gpg] https://apt.authelia.com stable main" \
     | sudo tee /etc/apt/sources.list.d/authelia.list
   sudo apt update && sudo apt install authelia
   ```

2. Secrets (root only):

   ```sh
   sudo install -d -m 0700 /etc/authelia/secrets /var/lib/authelia
   for s in session storage jwt; do openssl rand -hex 64 | sudo tee /etc/authelia/secrets/$s >/dev/null; done
   sudo chmod 600 /etc/authelia/secrets/*
   sudo mkdir -p /etc/systemd/system/authelia.service.d
   printf '[Service]\nEnvironment=AUTHELIA_SESSION_SECRET_FILE=/etc/authelia/secrets/session\nEnvironment=AUTHELIA_STORAGE_ENCRYPTION_KEY_FILE=/etc/authelia/secrets/storage\nEnvironment=AUTHELIA_IDENTITY_VALIDATION_RESET_PASSWORD_JWT_SECRET_FILE=/etc/authelia/secrets/jwt\n' \
     | sudo tee /etc/systemd/system/authelia.service.d/wgctl.conf
   ```

   The `storage` key encrypts Authelia's database (TOTP secrets): without it the database cannot be read, so keep it with your backups.

3. Configuration: take [templates/authelia-configuration.yml.example](../../templates/authelia-configuration.yml.example), replace `example.com` with the hub domain, add a rule for each SSO site and save it as `/etc/authelia/configuration.yml`. The default policy is `deny`: a site without a rule opens for nobody.

4. Users (`/etc/authelia/users.yml`, 0600):

   ```sh
   authelia crypto hash generate argon2     # enter the password, copy the $argon2id$... line
   ```

   ```yaml
   users:
     admin:
       displayname: 'Administrator'
       password: '$argon2id$...'
       email: admin@example.com
       groups: ['admins']
   ```

5. Start and check: `sudo authelia validate-config --config /etc/authelia/configuration.yml`, then `sudo systemctl enable --now authelia` and `curl -s 127.0.0.1:9091/api/health`.

## Portal and sites

```sh
sudo wgctl site add auth http://127.0.0.1:9091 --note "SSO"
sudo wgctl grant LAPTOP auth          # every key that will sign in to SSO sites
sudo wgctl site set nas --sso on
```

If a public site is behind SSO, the portal must be public too: `sudo wgctl site set auth --public on`.

First sign-in: open the site, sign in with the password, add TOTP or a passkey. Until mail is set up, Authelia writes the one-time code for that to `/var/lib/authelia/notification.txt` (`sudo tail /var/lib/authelia/notification.txt`).

## Users, access and the home page

Users can be managed in wgctl and in the panel (the Users section) instead of editing `users.yml` by hand:

```sh
sudo wgctl sso user import                       # once: move existing users (passwords and 2FA are kept)
echo 'a-password-of-10+' | sudo wgctl sso user add anna --display "Anna" --role user --groups team --password-stdin
sudo wgctl sso user add guest                    # without --password-stdin: a random password, shown once
sudo wgctl sso user set anna --role admin --groups team
sudo wgctl sso user set anna --disabled on
sudo wgctl sso user reset-2fa anna               # TOTP and passkeys removed, the user adds them again
sudo wgctl sso user rm guest
sudo wgctl sso user list
```

**Roles.** Every user has one role: `admin` (password and a second factor), `user` (password) or `viewer` (read only, password). The role reaches the services as a group of the same name in the `Remote-Groups` header, so each service maps it to its own three roles. The service itself enforces read-only access. Extra groups (`--groups`) are for access to particular sites.

Passwords go on stdin only, never in the command line. wgctl writes `users.yml` itself (PBKDF2-SHA512, which Authelia reads); Authelia picks the file up without a restart, so sessions survive.

**Who may enter a site.** `sudo wgctl site set nas --sso-allow "anna,group:team"`: after sign-in Caddy lets only these users and groups through to the service, everyone else sees a "No access" page. `--sso-allow none` lets everyone who signed in through again. Authelia then needs two rules for the whole domain: admins sign in with a password and a second factor, everyone else with a password:

```yaml
access_control:
  default_policy: deny
  rules:
    - domain: ['example.com', '*.example.com']
      subject: 'group:admin'
      policy: two_factor
    - domain: ['example.com', '*.example.com']
      policy: one_factor
```

**A user's keys.** `sudo wgctl set LAPTOP --owner anna`: VPN sites of that key appear on anna's home page.

**Home page.** `sudo wgctl sso portal on` makes the domain itself (`https://example.com`) public through Cloudflare. After signing in through SSO everyone sees their sites: public ones, SSO sites they may enter and VPN sites of their keys. To have Authelia send users there after sign-in, set `default_redirection_url: 'https://example.com'` under `session.cookies` in `configuration.yml`. The sign-in page must be public too: `sudo wgctl site set auth --public on`. Keep technical sites (APIs, data intake) off it with `sudo wgctl site set NAME --home off` or the checkbox in the site settings; sites reached through the VPN get green cards there.

## Good to know

- Do not use `networks` in Authelia rules: for public sites the portal sees the Cloudflare address, not the visitor's.
- Backends with their own login (web panels) still ask for their password after SSO; SSO does not replace it, it adds a layer in front.
- If Authelia is down, SSO sites return an error and all other sites work as usual. To take SSO off quickly: `sudo wgctl site set NAS --sso off`.
