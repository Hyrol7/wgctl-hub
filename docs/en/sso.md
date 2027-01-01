# Single sign-on (SSO)

A site with `--sso on` opens only after signing in through the SSO portal: Caddy asks the portal before every request (`forward_auth`), and whoever has not signed in is sent to its login page. One sign-in covers all such sites of the domain. It is an extra layer on top of access by WireGuard key: for a VPN site a person still needs a key with access to it.

wgctl only configures Caddy. The portal itself is installed separately; the steps below are for [Authelia](https://www.authelia.com/): a single Go program that takes about 30–60 MB of memory on the VPS, with password + TOTP or passkey sign-in.

## What wgctl does

- `sudo wgctl site set NAS --sso on|off` turns the check on or off for a site, on the VPN path and on the public one (with `--paths` the check sits inside the allowed paths).
- Before the check Caddy removes `Remote-User`, `Remote-Groups`, `Remote-Email`, `Remote-Name` from the request; after sign-in only the portal sets them. The backend can trust them to know who came. On a site without SSO they are removed as well, and so are the spellings with `_` (`Remote_User`), which PHP and Python applications cannot tell apart.
- The session cookie of Authelia stays at the hub: no backend gets it, whether the site has SSO or not. Whoever has that cookie is signed in as its owner on every site.
- A password in the `Authorization` header does not sign in to an SSO site. The header goes to the backend unchanged, so tokens of the application itself work.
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

2. Secrets (only root and the group `authelia`, which the service runs as, may read them):

   ```sh
   sudo install -d -m 0750 -o root -g authelia /etc/authelia/secrets
   sudo install -d -m 0700 -o authelia -g authelia /var/lib/authelia
   for s in session storage jwt; do openssl rand -hex 64 | sudo tee /etc/authelia/secrets/$s >/dev/null; done
   sudo sh -c 'chown root:authelia /etc/authelia/secrets/* && chmod 640 /etc/authelia/secrets/*'
   sudo mkdir -p /etc/systemd/system/authelia.service.d
   printf '[Service]\nEnvironment=AUTHELIA_SESSION_SECRET_FILE=/etc/authelia/secrets/session\nEnvironment=AUTHELIA_STORAGE_ENCRYPTION_KEY_FILE=/etc/authelia/secrets/storage\nEnvironment=AUTHELIA_IDENTITY_VALIDATION_RESET_PASSWORD_JWT_SECRET_FILE=/etc/authelia/secrets/jwt\n' \
     | sudo tee /etc/systemd/system/authelia.service.d/wgctl.conf
   ```

   The `storage` key encrypts Authelia's database (TOTP secrets): without it the database cannot be read, so keep it with your backups.

3. Configuration: take [templates/authelia-configuration.yml.example](../../templates/authelia-configuration.yml.example), replace `example.com` with the hub domain, add a rule for each SSO site and save it as `/etc/authelia/configuration.yml`. The default policy is `deny`: a site without a rule opens for nobody.

4. Users (`/etc/authelia/users.yml`, root:authelia, 0640):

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

   wgctl adds `/etc/authelia/wgctl.yml` by itself: Authelia reads the users again after every change and asks for them at every request, and passwords are changed only in wgctl.

5. Start and check: `sudo authelia validate-config --config /etc/authelia/configuration.yml`, then `sudo systemctl enable --now authelia` and `curl -s 127.0.0.1:9091/api/health`.

## Portal and sites

```sh
sudo wgctl site add auth http://127.0.0.1:9091 --note "SSO"
sudo wgctl grant LAPTOP auth          # every key that will sign in to SSO sites
sudo wgctl site set nas --sso on
```

If a public site is behind SSO, the portal must be public too: `sudo wgctl site set auth --public on`.

First sign-in: open the site, sign in with the password, add TOTP or a passkey. Authelia asks for a one-time code for that. The hub sends it to the person in Signal at once: to the number in the SSO profile (`sudo wgctl sso user set anna --phone +380…` or *User details* in the panel), or else to the number of a key that belongs to them alone. Without a number, or when Signal does not work, the code is on the user's page in the panel for five minutes. The code itself never gets into the admin group, the journal or the log.

The hub takes the codes from `/var/lib/authelia/notification.txt` (`notifier.filesystem`), and only for users managed by wgctl. If Authelia sends mail, the codes go by mail and the hub does not see them. To check the service: `systemctl status wgctl-code.path`.

## Users, access and the home page

Users can be managed in wgctl and in the panel (the *SSO users* page) instead of editing `users.yml` by hand:

```sh
sudo wgctl sso user import                       # once: move existing users (passwords and 2FA are kept)
echo 'River-7-under-stones' | sudo wgctl sso user add anna --display "Anna" --role user --groups team --password-stdin
sudo wgctl sso user add guest                    # without --password-stdin: a random password, shown once
sudo wgctl sso user set anna --role admin --groups team
sudo wgctl sso user set anna --disabled on
sudo wgctl sso user reset-2fa anna               # TOTP and passkeys removed, the user adds them again
sudo wgctl sso user rm guest
sudo wgctl sso user list
```

**Roles and groups.** Every user has one role: `admin`, `user` or `viewer` (read only). Who needs a second factor is chosen for each user, see below. The role reaches the services as a group of the same name in the `Remote-Groups` header, so each service maps it to its own three roles. The service itself enforces read-only access. Extra groups (`--groups`) are for access to particular sites. In the panel these are the "default groups" of the profile; the page of the user shows what each site really receives.

**What a password must be.** At least 10 characters, Latin letters only, with an upper-case letter, a lower-case letter and a digit. The only signs allowed are ``!"№#$;%:?*()-_=+&^~\|]}[{/><``; spaces are refused. The hub also refuses popular passwords (`Password123!`, `Qwerty12345`), the person's own login with digits, and passwords made of a few repeated characters. The rules are the same on the home page, behind a one-time link, in the panel and in the terminal. Passwords set earlier keep working.

Passwords go on stdin only, never in the command line. wgctl writes `users.yml` itself (PBKDF2-SHA512, which Authelia reads); Authelia picks the file up without a restart, so sessions survive.

**Who may enter a site, and as what.** One user can have different roles on different sites. Each site lists the standard roles it accepts and its own groups, then grants them:

```sh
sudo wgctl site set nas --sso-roles admin,user --sso-groups sound-editors,uploaders
sudo wgctl site grant nas anna --role admin --groups sound-editors
sudo wgctl site grant nas group:team --role user      # everyone in the SSO group team
sudo wgctl site grant nas '*' --role profile          # everyone who signed in, with their own role and groups
sudo wgctl site revoke nas '*'
```

After sign-in Caddy lets through only users with a grant on that site; everyone else sees a "No access" page. A role is a group too: a grant may hold one group or several, standard ones (`admin`, `user`, `viewer`) and the site's own, for example `--groups sound-editors` alone. For such a grant Caddy rewrites `Remote-Groups` for the backend to exactly these groups (`admin,sound-editors`), so the service sees the rights on this site, not the global ones. `--role profile` keeps the groups the portal gave (the user's global role and groups), and only for the roles the site accepts. When several grants fit, the user's own one wins, then an SSO group, then `*`. Identity headers sent by the visitor are still removed before the check. A site that gets `--sso on` starts with `*` (everyone who signed in, as before); `wgctl site list --json` shows `sso_roles`, `sso_groups` and `sso_grants`. The 1.x form `--sso-allow "anna,group:team"` still works and gives `profile` grants (`none` = `*`).

**Several changes at once.** `wgctl access apply` takes a JSON batch on stdin (key and location sites, TCP services, site roles, groups and grants, key owners), checks all of it first and applies it with one Caddy reload: all or nothing, `--dry-run` only checks. The panel uses it for the Access page.

```sh
echo '{"sites": {"nas": {"grant": {"bob": {"role": "user", "groups": ["uploaders"]}}, "revoke": ["carl"]}},
       "keys": {"laptop": {"grant": ["nas"], "owners_add": ["bob"]}},
       "services": {"rdp": {"add": ["laptop"]}}}' | sudo wgctl access apply
```

**Upgrading from 1.x.** The first run of 1.9 turns every site's allow list into grants, so nobody gains or loses access: a listed user (or, with an empty list, every user wgctl manages) gets their current role and extra groups on that site, a listed group gets a `profile` grant, and with a users file kept by hand an empty list becomes `*`. The state from before is kept in `/etc/wgctl/backup/state.json.before-v4`.

**End date.** An account of a guest or a contractor can have a last day: the field **Valid until** in the panel or `sudo wgctl sso user set anna --expires 2027-01-31` (`none` removes it). Three days before, the hub reminds the person in Signal and the admin group; after that day it closes sign-in. To open it again, set a new date. The last admin who can still sign in is not closed this way, the hub only writes about it.

**A password only its owner knows.** Instead of making up a password and passing it on, send an invitation: in the "New user" window or with `sudo wgctl sso user add ira --phone +380671234567 --invite`. The hub sends a Signal link to the home page, where the person sets the password. Without a number, or when Signal does not work, the link is shown to the admin once. It works for a day and only once; a new link cancels the one before. A forgotten password is recovered the same way: "Send a link" on the user's page or `sudo wgctl sso user invite ira`; the old password works until a new one is set, 2FA stays. The home page has to be on (`sudo wgctl sso portal on`).

**Changing the password.** At the bottom of the home page there is "My password": the current password and the new one twice. After the change all sessions of that person close (without Redis, Authelia restarts and everybody signs in again). There are five attempts in 15 minutes.

**Sign-in blocked.** After several wrong passwords in a row Authelia does not let a person in for a while even with the right one (`regulation` in `configuration.yml`). The panel shows it in the list and on the user's page, with the button **Unblock**; the same in the terminal: `sudo wgctl sso user unblock anna`. If it was not them, somebody is guessing the password: better wait and look at "Recent sign-ins".

**Second factor per user.** At first every admin is asked for it (the rules below). `sudo wgctl sso user set anna --2fa on|off`, or the button in the user's card, sets it for each user: the first change rewrites the `group:admin` rule in `configuration.yml` to the service group `group:2fa` (a copy is kept, today's admins keep their second factor, Authelia restarts), later changes only touch the users file. A new admin, or a user given the group admin, has the second factor at once; the others sign in without it until you turn it on.

**Look of the sign-in page.** `sudo wgctl sso look --theme dark --logo hub` sets the theme (`auto`, `light`, `dark`, `grey`, `oled`) and the logo; your own PNG: `base64 -w0 logo.png | sudo wgctl sso look --logo -`. Back to the original: `--reset`.

Authelia then needs two rules for the whole domain: admins sign in with a password and a second factor, everyone else with a password:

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

**A user's keys.** A key can have several owners and a user several keys: `sudo wgctl set LAPTOP --owners anna,bob`, `--owner-add bob`, `--owner-rm bob` (`--owner anna` replaces them all, as in 1.x). VPN sites of that key appear on every owner's home page.

**Home page.** `sudo wgctl sso portal on` makes the domain itself (`https://example.com`) public through Cloudflare. After signing in through SSO everyone sees their sites: public ones, SSO sites they may enter and VPN sites of their keys. To have Authelia send users there after sign-in, set `default_redirection_url: 'https://example.com'` under `session.cookies` in `configuration.yml`. The sign-in page must be public too: `sudo wgctl site set auth --public on`. Keep technical sites (APIs, data intake) off it with `sudo wgctl site set NAME --home off` or the checkbox in the site settings; sites reached through the VPN get green cards there. From 24 December to 7 January the page is festive (snow, a garland, a greeting); to turn that off: `sudo wgctl sso portal --festive off`.

![Home page of a user](../img/home.png)

**Requests from the home page.** Below the sites everyone sees *My devices* (their keys, until when each works) and *My requests*. A person can ask for three things, and nothing opens until an admin answers:

- a site: the "No access" page of a site has the button *Ask for access*. Sites that are closed to a person are not listed anywhere; they can only ask for one whose address they know;
- a longer term of their key, from 14 days before its end and after it. A key that an admin disabled cannot be asked for;
- *Device lost*: a critical message to the group. The key keeps working until an admin disables it.

Only SSO users can ask, five requests a day at most (a lost device is always accepted), one open request about one thing; after a refusal the same thing can be asked for again in a day. Answers are kept for 30 days, the person sees them on the home page and gets them in Signal.

The panel answers them on the page *Requests*: the time (1, 7, 30 days or forever), the groups on the site and, for a site over VPN, the keys. From the terminal:

```sh
sudo wgctl request list
sudo wgctl request approve 12 --days 7 --groups viewer    # a site; --keys laptop for a site over VPN
sudo wgctl request approve 13 --days 90                   # a key: 90 days more
sudo wgctl request refuse 14 --text "Ask the accountants"
```

Access for a time ends by itself after the last day; access given by hand on the Access page stays. After a rollback to a version older than 1.25 nothing closes it: revoke it by hand.

## Sign-in for applications outside the VPN (OIDC)

Authelia can be an OpenID Connect sign-in provider for sites and applications that do not go through this hub: behind Cloudflare Access or with their own OIDC sign-in (Grafana, Portainer, your own projects). The logins, roles and the choice of who needs a second factor are the same as for SSO sites.

Needed: the users are managed by wgctl (`sudo wgctl sso user import`) and the sign-in page is public (`sudo wgctl site set auth --public on`), because applications and Cloudflare reach it from the internet.

```
sudo wgctl sso oidc on              # signing keys are created automatically
sudo wgctl sso oidc                 # addresses for applications: issuer, discovery, token, jwks
```

wgctl writes the `identity_providers.oidc` section to its own file `/etc/authelia/oidc.yml` and adds the drop-in `authelia.service.d/wgctl-oidc.conf` so Authelia reads it after `configuration.yml`. Before every change wgctl checks the whole configuration (`authelia validate-config`); if Authelia refuses it, the file goes back to what it was. Authelia reads OIDC only at start, so every client change restarts it: sessions live in memory, all SSO users sign in again.

**Cloudflare Access.** `sudo wgctl sso oidc client add cf --cloudflare TEAM` (TEAM as in `TEAM.cloudflareaccess.com`). The secret is shown once. In Cloudflare: Zero Trust → Integrations → Identity providers → Add → OpenID Connect; App ID `cf`, the client secret, Auth URL `https://auth.example.com/api/oidc/authorization`, Token URL `https://auth.example.com/api/oidc/token`, Certificate URL `https://auth.example.com/jwks.json`, turn on PKCE, OIDC Claims `preferred_username`, `groups`. Then pick this login method in the Access application and write rules on the `groups` claim (`admin`, `user`, `viewer` or your own groups).

**Your own application.** `sudo wgctl sso oidc client add grafana --name Grafana --redirect https://grafana.example.org/login/generic_oauth`. Configure the application with the discovery address `https://auth.example.com/.well-known/openid-configuration`, the client_id and the secret; scopes `openid profile email groups`, PKCE S256 is required. An application without a server (SPA, mobile): `--public`, no secret. The secret is sent with `client_secret_basic`; if the application can only POST it, `--auth-method client_secret_post`.

**On the home page.** An application stands next to the sites for those who may sign in to it. Its address is taken from the redirect URI; set another with `sudo wgctl sso oidc client set grafana --url https://grafana.example.org/`, and `--url none` removes the card. Cloudflare Access has no page of its own, so it is not shown without `--url`. In the panel all of this is on the Applications page.

**Who may sign in.** `--site SITE` lets in the same people as that SSO site, and the Access page then gives both with one cell. Or a list of its own: `--allow "anna,group:ops"` when adding, or `sudo wgctl sso oidc client set ID --allow ...`; without a list, every SSO user. Everyone else is refused by Authelia and never reaches the application. A new secret: `client set ID --new-secret` (the old one stops working at once). The same in the panel: SSO users → *Applications (OIDC)*; turning on, a new secret and deleting need a code.

The application gets `preferred_username` (the login), `name`, `email` and `groups` in the ID token. For an application linked to a site (`--site`) the groups are the ones of that site; without a link they are the user's own role and groups. An application that checks the granted scopes strictly will see `wgctl_groups` there instead of `groups`; if it refuses to sign in because of that, unlink it (`--site none`). Per-site groups need Caddy 2.8 or newer. Tie the account in the application to `sub` or `preferred_username`. Do not give the login of a removed person to somebody else: applications would take the new user for the old one.

**Ending access.** A disabled or removed user is out of the SSO sites at once and cannot sign in to an application again. A session already open in an application outside the hub is its own: end it there. A token it already has works for up to an hour. A new password, a reset of the second factor or the button **Sign out everywhere** ends the old sessions. With sessions in Redis (below) only that person signs in again; without Redis Authelia restarts and everyone does.

**Sessions in Redis.** Authelia keeps sessions in its memory, so each restart signs everyone out. To avoid that, install Redis and move the sessions there:

```bash
sudo apt install redis-server && sudo systemctl disable --now redis-server
sudo wgctl sso sessions on
```

The standard Redis service is not needed: wgctl runs an instance of its own, `wgctl-sessions`, without any network and with a socket only the user `authelia` can open. The sessions in it are encrypted with the secret of Authelia and outlive a reboot of the VPS. Everyone signs in again once during the move. Back to the old way: `sudo wgctl sso sessions off`. If `configuration.yml` already has a `redis` of its own, remove it first. Sessions are not part of a backup: on a new server run `sso sessions on` again.

**Who is signed in now.** The SSO users page shows who is signed in and which sites they opened in the last 5 minutes; the page of a person also lists the open sessions: when they signed in, the last request, whether there was a second factor. In a terminal: `sudo wgctl sso online`. Sessions can be seen only when they are in Redis; the sites come from Caddy's log, so a site with its log turned off (`--log off`) does not appear. For a session remembered on a device Authelia does not write the time of the last request.

## Good to know

- Do not use `networks` in Authelia rules: for public sites the portal sees the Cloudflare address, not the visitor's.
- Backends with their own login (web panels) still ask for their password after SSO; SSO does not replace it, it adds a layer in front.
- If Authelia is down, SSO sites return an error and all other sites work as usual. To take SSO off quickly: `sudo wgctl site set NAS --sso off`.

## SSO does not work after a reboot

The Authelia package has a rule, `/usr/lib/tmpfiles.d/authelia.conf`, that sets 0640 on everything in `/etc/authelia` at every boot, directories too, and then `secrets` cannot be entered. Since version 1.26 the hub replaces it with `/etc/tmpfiles.d/authelia.conf` by itself; a file that is already there is left alone.

If `sudo journalctl -u authelia -b` says `permission denied`, the service may not read its files. Nothing shows it before the reboot: a running Authelia read them earlier. The panel warns about it in "Needs attention" and in Signal. The fix:

```sh
sudo sh -c 'chown root:authelia /etc/authelia/secrets /etc/authelia/secrets/* /etc/authelia/users.yml'
sudo sh -c 'chmod 640 /etc/authelia/secrets/* /etc/authelia/users.yml; chmod 750 /etc/authelia/secrets'
sudo chown -R authelia:authelia /var/lib/authelia
sudo systemctl reset-failed authelia; sudo systemctl restart authelia
```
