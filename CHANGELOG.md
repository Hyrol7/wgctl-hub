# Changelog

## 1.30.0

- The map on the overview shows the networks: who is in which one, arrows of the allowed connections and the traffic along them, now, for a day and for a
  week. The view with the hub in the middle stays one click away. Hubs without networks keep the map they had.
- From the map: add a rule, change its direction or delete it, check whether one member reaches another, add a key to a network, search, filter, full screen.
- Traffic of every rule, with a chart and the time it was last used (`wgctl net traffic`). Rules unused for 30 days are named.
- Refused attempts of the last day: who tried to reach whom and on which port, with a button to allow it.
- A network can be paused and resumed (`wgctl net pause`, `wgctl net resume`): access closes at once, rules and configs stay.
- A rule for a time (`--for 2h`, `7d`, `day`): it closes by itself, and the journal says so.
- Going back to 1.29: it ignores pauses and time limits, so delete paused and timed rules first.

## 1.29.0

- Networks: keys and locations can now reach each other directly, by rules. A new page "Networks" in the panel and `wgctl net`: create a network, add keys
  and locations, and allow who connects to whom, on which ports, one way or both ways. A new network is closed until it has rules; networks are apart
  until a rule joins them. A map of who sees whom and a check "would this connection pass" are on the page of a network.
- Hubs installed earlier need `sudo wgctl net setup` once (it shows the firewall changes and asks). Nothing changes for keys and locations outside networks.
- Members need a one-time config change; the panel shows the exact line for a key and ready commands for a MikroTik router.
- A location's MikroTik is set up in one paste: the tunnel and a firewall that lets in only what your sites, services and networks need.
  `wgctl location rules` and the page of the location give the firewall again, without keys, after a new site or rule.
- Clashing addresses: a refusal names a free network to use, later clashes (Docker on the VPS, a peer added by hand) show on the page of the location,
  very common networks and a key that is inside the location it connects to get a warning.
- Security: forwarding is on only inside the tunnel and only while some rule exists; a deleted rule or a disabled key cuts open connections at once.

## 1.28.2

- SSO passwords: a new password needs at least 10 characters with an upper-case letter, a lower-case letter and a digit; letters are Latin only, of signs only
  `!"№#$;%:?*()-_=+&^~\|]}[{/><` are allowed. Popular passwords, the login with digits and a few repeated characters are refused. The same
  rules on the home page, behind a one-time link, in the panel and in the terminal; each form says what is wrong. Passwords set earlier keep working.
- Security: a one-time code or a password link for a person without a Signal number of their own no longer goes to the number of a key that
  has several owners: it could be somebody else's. Such a code or link is shown in the panel instead.
- Requests: the answer about a site comes to the number in the person's SSO profile. Until now only the number of a key was used, so a person
  without such a key got no answer in Signal.
- A visitor who closes the page while a form is being handled no longer leaves an error trace in the system log.

## 1.28.1

- Panel, security: a new password or a password link for an SSO user, a new admin, making a user an admin and changing the Signal number of an
  admin now need a fresh code or a passkey, as the group admin on the Access page does. Until now a panel left open was enough to sign in to
  the sites as another person.
- Panel: a closed page frees its place among the pages with live numbers at once, not after 15 seconds.
- Panel, home page and the pages for refused access: green and amber words are darker in the light theme and easier to read; so is the sample message among
  the message templates in the dark theme. Rows of fields in windows no longer stick together.

## 1.28.0

- SSO users: the panel shows who is signed in right now and which sites they have opened in the last five minutes, and from which key. The page
  of a person lists the open sessions: since when, the last request, with or without a second factor, remembered on the device or not. "Sign out
  everywhere" is next to them. In a terminal: `sudo wgctl sso online`. Sessions can be seen when they are kept in Redis
  (`sudo wgctl sso sessions on`); the sites are shown without it too.

## 1.27.0

- SSO: the one-time code a person needs to add TOTP or a passkey comes to them in Signal at once. Nobody has to read Authelia's file on the
  VPS any more. An SSO user has a Signal number of their own; without one the number of their key is used, and without any number, or when
  Signal does not work, the code is on the person's page in the panel for the five minutes it is valid. It never gets into the group, the log
  or the journal.
- SSO: a new user can get an invitation instead of a password: a one-time link in Signal (or shown once to the admin), where the person sets
  the password. It works for 24 hours. A forgotten password is recovered the same way (`wgctl sso user invite`).
- Home page: everybody can change their own password. All their sessions end after that.
- SSO: the sessions of Authelia can live in Redis on the hub (`sudo wgctl sso sessions on`). A restart of Authelia then signs nobody out, and a
  new password, a reset second factor or a removed user ends only the sessions of that person. "Sign out everywhere" on the user's page.
  Redis is an instance of its own without any network, open to Authelia only. Without Redis everything works as before.
- SSO: when Authelia blocks a person after too many wrong passwords, the panel says so and until when, and one button lets them in again
  (`wgctl sso user unblock`).
- SSO: once 2FA is chosen per user, a new admin and a user given the role of admin have it at once. Admins who already work with a password
  alone are marked in the table and stay as they are.
- SSO: an account can have an end date, for guests and contractors. The person and the group get a reminder three days before; after the last
  day sign-in and the open sessions close by themselves. The last admin who can sign in is never closed this way.
- Applications (OIDC) have a page of their own in the panel: who may sign in to each, its address, the details to enter in it. They used to
  be hidden in the settings.
- Home page: applications stand together with the sites, for those who may sign in to them. The address is taken from the redirect URI or set
  by hand (`wgctl sso oidc client set NAME --url`, `none` hides it). The page of a user lists their applications too.
- Location page: the devices of the network are in an even table, and each one shows whether it may open the panel. Access is opened (with a code, after the address check) and closed right there.
- TCP services (SSH, RDP, VNC) can be given to a whole location or to one device in it, not only to keys. A device gets a service only after
  the hub has seen its own address, and loses it when the address changes.
- Access to a service is changed only on the Access page; the page of the service shows who has it. The pages of a location and of a device
  list their services.
- Waking a PC can be set up from the table also before its address is checked.

## 1.26.0

- Network map: the two traffic lanes of a link run closer together and grow less with the speed.
- The Log page opens faster on a big log: the list of names for the filter no longer reads every row.
- Removed code, styles and icons that nothing used any more.
- Guides brought up to date with the panel (Access page, roles on the map, SSO groups, requests, updating); the upgrade from the unreleased 3.x is gone from them. New pictures in the light theme: keys, sites, a location, activity and the home page.
- `tools/screenshots.py --docs` draws the pictures of the guides with a month of made-up history and live traffic.
- A test checks that every `wgctl` command, link and picture in the guides exists and that both languages are in step.

- Fixed in the SSO guide: the secrets of Authelia were closed to the user its service runs as, so it could fail to start, for example after a
  reboot. The guide now has the right owner and modes and a section on repairing them.
- Fixed: Authelia did not start after a reboot of the hub. A tmpfiles rule of its package closes the directory with the secrets at every boot;
  the hub now replaces the rule with a right one (`/etc/tmpfiles.d/authelia.conf`).
- Security: `/etc/authelia` belongs to the user of Authelia, and root wrote files there through a predictable temporary name; a link in its
  place could have given a broken-in Authelia root's write access. Links are no longer followed.
- Security: `Remote-User`, `Remote-Groups`, `Remote-Email` and `Remote-Name` from a visitor are removed on sites without SSO too, so nobody can
  call himself an admin to an application that trusts them.
- Audit of SSO and OIDC against a real Authelia and Caddy:
  - Security: every site of the domain received the session cookie of Authelia, so a broken-in backend could enter the other sites as its
    visitors. The cookie now stays at the hub.
  - Security: `Remote_User` and the like (with `_`) from a visitor are removed: PHP and Python applications read them as `Remote-User`.
  - Security: a visitor could hide `Remote-User` or `Remote-Groups` from the backend by naming them in `Connection`.
  - Security: an application linked to a site got the user's groups of the hub, not of the site: a `viewer` there who is `admin` on the hub
    came as `admin`. It now gets the groups of its site.
  - Security: with the configuration of the guide a disabled user, a removed one or an old password worked until Authelia restarted. wgctl now
    adds `/etc/authelia/wgctl.yml`, and such changes count at once. Authelia restarts once after the update.
  - Security: a new password and a reset of the second factor end the sessions opened before (of all users: Authelia cannot end only one).
  - Security: two users cannot have the same email, since applications may tie accounts to it.
  - A password in `Authorization` no longer signs in to an SSO site; it used to go on to the backend.
  - Fixed: a grant "as in the profile" next to a grant for everyone kept the groups of the wider one.
  - The guides tell how access ends in applications outside the hub.
- A wider audit of Authelia and Caddy against known server and web attacks (request smuggling, source-address spoofing with `X-Forwarded-For` or `X-Real-IP`, the `..;` path-parameter traversal, open redirect, OIDC `alg=none`, claims and `request_uri` tricks). Two more things hardened:
  - An internal site no longer passes a visitor's `X-Real-Ip`, `Forwarded` or `Via` header to the backend; Caddy sets the forwarding headers itself. A public site still gets them from Cloudflare.
  - On a `--paths` site a request whose path contains `..`, `;` or a backslash is refused, because a backend such as Tomcat could read `/api/..;/x` as `/x` and reach a path the list does not allow. A path that truly needs `;` (a matrix parameter) no longer passes such a site.
- The home page and the pages shown instead of a site have the logo and the icon of the panel, also in the festive look.
- `--log hide-path` also drops the `Referer` and `Location` headers, which repeated the hidden address in the log.
- The panel compresses its pages (three to ten times smaller), and several pages and the quick search read the hub's data at once.
- The pages the hub shows instead of a site have the font, colours and shapes of the panel. Their font is at `/.wgctl-font/` of every address.
- The hub checks that Authelia may open its files and warns in the panel and in Signal before a restart fails.

## 1.25.0

- **Home page in the look of the panel**, light or dark as on the device; the festive look stays on top of it until 7 January. Below the
  sites everyone sees their devices, until when each key works, and their requests.
- **Requests**: the "No access" page of a site has a button to ask for access, a key that ends soon can be extended on request, and a lost
  device is reported with one button. Nothing opens by itself: an admin answers on the new page Requests (or with `wgctl request`), for 1, 7,
  30 days or forever, and the hub closes access for a time itself. The answer comes to the home page and to Signal. Only SSO users can ask,
  five times a day at most. Needs `wgctl sso portal on`.
- Requests are taken by `wgctl-ask`, a new program with its own user, without network and without access to wgctl or its agent; see
  docs/en/security.md. **After a rollback to an older version** access given for a time is no longer closed by itself.
- New notifications: a request (admins' group), an answer (the person), a lost device (critical, admins' group), each with a template.
- The home page sends a strict Content-Security-Policy and cannot be framed.
- The Access page answers a click about five times faster on a hub with many keys and sites.
- Fixed: `wgctl-agent` could rarely miss the signal to stop, so that a restart or an update waited for a minute and a half.
- Network map: servers stand on the inner orbit, between the locations; the outer one is for admin and client devices. Servers that do
  not fit there stay outside.
- The "Turn on" button of a PC is blue.
- Settings: the buttons that delete a sign-in key are red, and the strip of address ranges no longer marks the numbers in use.
- Phones and narrow windows: recent visits are a list of two lines, the roles of a new key stand one under another, two buttons of a card no
  longer squeeze its title, long labels wrap instead of cutting the values, and the number ranges stand under the names of their groups.
- The pages shown instead of a site (no access, not found, access off, site down) have the look of the panel, light or dark as on the
  device, a small moving picture for every reason and a button to the main page (while `wgctl sso portal` is on).
- Templates: the headings of the list stand out from the templates under them.
- Templates: the preview, the test and the real message come from one place and look the same: header, icon, time, text and link. The
  test only adds the word "test" to the header, can be repeated at once and never holds back a real message.
- Sign-ins and failed sign-ins have templates of their own with the name, the address and how it was confirmed: sign-in, sign-in from a
  new place, failed sign-in, right password with a wrong code, blocked. Saved texts with `{text}` go on working.
- Fixed: after typing in a template, another one opened with the text of the previous. The panel now asks before leaving unsaved text,
  and a late answer no longer replaces the page opened after it.
- Messages to users are no longer bold as a whole, and `{link}` is never empty.
- Fixed: the time in "Recent notifications" was split into two lines since 1.24.0.
- Log: the filters stand in two rows, the days and their buttons in the second one.
- Activity: keys (with locations and devices) and SSO accounts are never in one list. Each has its own matrix and its own bars, the filter
  has two groups, and recent visits show the key and the account in two columns. A key now counts everything opened through it, an account
  only what was opened signed in. The page of a site has the site's name as its heading. In `wgctl activity --json` the `cells` and
  `recent` carry `who` and `usr`.
- Access page: the headings of the columns stand level (name, description, then place, "public" and SSO), columns have one width, and the
  buttons that switched a whole row or column are gone.

## 1.24.0

- **Activity**, a new page: who opens which sites. Requests over a day, a week, a month, 90 days or a year with the change to the period
  before, a matrix of people and sites, the busiest sites and people, working hours by weekday, refusals and recent visits. Filters by
  person, site and place; every person has a page with the last 24 hours. `wgctl activity --json` gives the same data. Page addresses
  inside the sites are not stored. Hours are kept for 90 days, daily totals for a year.
- On sites with SSO the statistics know the signed-in user, not only the key (needs Caddy 2.8 or newer).
- **Waking a PC**: a device of a location gets a "Turn on" button, which sends a Wake-on-LAN packet through the location's router and shows
  when the PC answers. It needs the PC's MAC address, one free address in the location's network and commands to run once on the
  router; the panel shows them for MikroTik. The hub gets no access to the router.
- **Updating from the panel**: Settings, Server, wgctl versions. The page shows what is new, asks for a code or a key, and then shows every
  step. If the new version does not start, the hub returns to the previous one and checks itself again. Pre-releases are offered only
  when switched on. In the terminal: `wgctl update status|check|start|rollback`, and `wgctl-update --auto`.
- `wgctl-update` refuses to run twice at once and keeps a history of updates.

## 1.23.0

**Before you upgrade:** admins no longer get private Signal messages, everything for them goes to the group chat. Without a group nobody is
told, so check Settings, Notifications (or run `sudo wgctl notify create-group "VPN"`).

- **Notifications were rebuilt.** A table of 18 events says what goes to the admins' group and what goes to users. Users have one common
  set, and the page of a key holds the exceptions for that device. Anything can be turned off; turning off sign-ins, failed sign-ins or
  changes of rights for the group needs a code, and the group is told about it. The journal keeps every event regardless.
- **Quiet hours** hold what is not critical and send it afterwards in one message. Repeats within 5 minutes become one line with a
  counter. The hour of the daily report is a setting (`wgctl-report.timer` now runs hourly).
- **Texts**, a page of its own: every message for the group and for the user can be reworded, with the data of the event as `{name}`,
  `{ip}` and so on, a preview, a try and the way back to the standard text.
- Backups and changes of the admin list go to the group. Routine admin actions (sites, locations, services) stay in the journal unless
  you turn them on. A key that shows up in another city or at another provider is an event of its own.
- **Access**: keys and SSO users have a tab each, the matrix takes the whole width, a phone shows a list. A bar at the bottom counts
  the unsaved changes, and "will it open?" goes through every gate step by step.
- **Role and groups are one notion.** A site receives one list, `Remote-Groups`, so a grant is now one group or several, also only the
  site's own (`wgctl site grant nas anna --groups editors`). Existing grants do not change; `admin` still needs a code.
- **Settings** have seven sections: Sign in, Keys, Notifications, Texts, SSO, Server, General. Every form opens in a window. A single
  session of the panel can be ended from the list.
- **Faster**: the pages of keys and locations read everything twice since 1.20.0, and any page did so right after a change. The page of a key
  now opens in about a fifth of the time after saving.

## 1.22.1

- The quick search window no longer shows at the bottom of every page: 1.22.0 gave its class to the connection line of a service.
  A closed window now stays hidden whatever styles it gets.
- `wgctl-agent` no longer writes "refused: malformed request" to its log when the panel restarts itself in the middle of a call.

## 1.22.0

- **Sites** are tables, one for every place they run at: a location, a device with a key, the VPS itself, the internet. A row shows the
  state with the response time, who has access and how the last 24 hours went. **Services** and **SSO users** are tables too.
- **The pages of a site, a service and a user** are groups, each with a line about what it is for: whether it works, who may open it,
  and the thing itself. Every form opens in a window; what needs a code still needs it.
- **A new site**: choose where it runs, then type the address. The hub checks whether it answers before anything is saved
  (`wgctl site check http://192.168.1.10:5000` does the same in the terminal, with the rules of a new site). A form that was not accepted
  comes back with everything you typed, except passwords.
- **A user has groups, not a role badge**: a user may be somebody else on every site, so the page of the user shows what each site
  receives in `Remote-Groups`. The role and groups of the profile are named what they are, the default ones. Rights do not change.
- The last sign-in of every SSO user, with filters "signed in within 7 days" and "never signed in", and the recent attempts on the page
  of the user.
- The command that connects to a service has a copy button.
- The window of address ranges says why a number is outside the limit of the hub and how to raise the limit.

## 1.21.0

- **Address ranges in the panel**: Settings, Keys. Locations and each role of a key may have several ranges (`10-19, 60-69`); the
  strip shows how the network is shared out while you type. Also `wgctl config --ranges "admin=10-19,60-69 client=70-250"`.
  They are written to `[addresses]` in `config.toml`; without it `[roles]` and `locations_from`/`locations_to` count as before.
  Existing keys and locations keep their addresses.
- A location never gets an address outside the range of locations. The page shows how many are free; when none is left, it says so
  instead of the form.
- **A key with a new number** is marked "waits for its new address" until the device really uses it. Before that WireGuard drops
  all the device sends, although it may look online.
- **One key on several devices is cut off.** The connection of such a key jumps between the same places and comes back, also when
  only the port differs (two computers behind one router). The key is disabled and you are told why; an admin key is only
  flagged. `double_use = "flag"` in `[policy]` flags all keys instead.
- **"It's me" trusts the network the key was flagged for**, not the one it uses at the moment, and "impossible travel" is silent
  between trusted networks: a spare satellite line no longer raises an alarm every time. Trusted networks are on the page of the key.
- **A state that needs you is explained** on the page of the key: what it means and what to do, step by step.
- **The log tells everything that happens on the hub and who did it**: each change from the panel or over SSH with its command, also
  one that failed; sign-ins to the panel, SSO and SSH; devices that connect, change networks, open private sites or are refused; restarts
  and updates. Phone numbers, e-mail and secret paths are left out of the commands. The past is taken over from the text log.
- **The Log page** filters by key, site, user, dates, IP, source and importance, with one button that resets it all; it has pages of
  25 to 200 rows and a CSV download. The log is a small database now (`journal_days = 365`, at most 300 thousand events), so any page
  opens as fast as the first. The same in the terminal: `wgctl log --client c/phone --from 2026-12-01 --ip … --find … --page 2`.
- **WG keys** are three tables: admins, servers, clients. The search and the filters work across them.
- Columns of the tables have fixed widths: the traffic, changing every second, no longer moves the table.
- Events and the history of addresses stand in straight columns. In the form of a new key the phone and the expiry date are always
  open. The rename link is gone from the list of locations: names are changed on the page of a location.

## 1.20.0

- **Every page has one layout**: the name, a mark when something needs a look (it opens the filter that shows it), one line of
  description, tiles with the main numbers, then one row with filters on the left and the search on the right. A narrow screen
  puts them on several rows. Page names are the same as in the menu.
- Locations, services and SSO users have filters and a search; the search is always there, whatever the filter.
- The log searches the text of events as you type, 2000 events back, not only by the name of a key.
- **Locations**: networks and addresses are one column that says what each address is; the title, the short name and the
  description are shown together. A narrow place shows less: the
  name, the state and what does not answer.
- **The page of a location** is three groups, each with a line about what it is for: what is in the network (connection, sites and
  services, devices), access (sites the whole network may open, this panel) and the router (names and addresses, config, danger
  zone). Every form opens in a window. Opening the panel to the whole network of a location is an action of its own and needs a
  code or a key; saving names no longer touches it.
- **Rename a location or a device in it**: the title, the short name and the description, in the panel or with
  `wgctl location rename home flat` and `wgctl location device-rename home laptop studio`. Keys, addresses, rights and charts
  stay, nothing changes on the router. A device now has a description: `wgctl location device-set home laptop --note "Desk"`.
- **WG keys** are a table like locations: name and role, state, address, sites, traffic, days to auto-revoke. A phone shows only the
  name, the role with the number, and the state. **The page of a key** is three groups: the device, access and the key itself.
- **Choose the address of a new key**: its last number, within the range of the role. The panel says at once whether it is free and
  offers the nearest free ones. An existing key can get another number too (its device then needs the new config).
  `wgctl addresses` lists the ranges and the numbers taken.
- Deleting a key frees its number at once; a disabled key keeps it. A number that a site or a service still points to is not given
  to another key, so requests never reach someone else's device; the deletion window names those sites.
- A device of a location has the same three groups: the address, access and the device itself.
- The key you are connected with now is marked before you disable or delete it. A refused form of a new key keeps the chosen sites.
  Changing the role of a key does not change its address by itself.

## 1.19.0

- **Overview** keeps general facts at the top: devices, locations, sites, the certificate and four tiles of the server.
  Everything that needs a person is in one wide block, "Needs attention": what happened, what it means, how to fix it and
  a link there. It covers services of the VPS, locations, sites, keys, the disk, memory, updates, backups, the certificate,
  notifications and recovery codes. Several sites down in one place are one line; advice is listed apart.
- A phone gets a simpler map instead of a list; the list opens under it.
- The menu says "failure", not "attention", when a site does not respond.
- **Devices on the map**: the colour and the sign say the role (admin, server, client), a pulsing ring says the state: green
  online, orange needs attention, red a problem. A device that is not connected is pale and has no ring.
- **Locations on the map** are cards: the name and a mark per site or service, each a link; what does not answer is named beside the card.
- **Network map**: a lane per direction (to the hub, from the hub): a pale band with dashes running the way the data goes, wider and quicker with more traffic. Pointing at the
  hub, a location or a device shows its live speed, the last minute and the total.
- The map holds up to seven locations; with more, those in trouble come first and the last card stands for the rest. It does
  not move while it is scrolled out of sight, and a background refresh no longer restarts the running lines.
- **The name of the hub** is set in Settings → Name and language, or with `wgctl config --brand "My VPN"`. It is in the menu,
  on the browser tab, on the sign-in page, on the SSO home page and in notifications.
- The bottom of the menu is one button with your login; theme, folding and sign-out are in its menu. The bell moved to the top.
- "Recent notifications" closes on a click outside it, and every card has the colour of its kind.
- Adding a sign-in key on a device that already has one (iCloud Keychain shares it between a Mac and an iPhone) says so,
  instead of "The object is in an invalid state".
- On a phone the tabs of Settings are one row that scrolls and no longer cover the page.
- Notification cards show the time under the icon, in the log also the date of older ones.
- The page "VPN connection lost" no longer fills the browser console with errors: it asks the hub rarely and only while it is
  seen, stops after a few minutes, and has a "Check the connection" button.
- Filters and tabs are separate buttons with a border; the chosen one is solid.
- **The log is a page of its own** in the menu, with the same filters. Old links to it on the overview lead there.

## 1.18.0

- **A new look of the panel.** One menu in groups (Network, Access, System) with counters and failures, which folds to icons; a bar at the bottom of a phone. One kind of button, its colour says what it does: green adds, blue extends, shows or downloads, orange changes, red disables or deletes, black is the main action.
- **Notifications are cards** at the top right that leave by themselves; errors stay until you close them. They name the object and what happens next, and a saved form lists the fields that changed ("Site nas saved. Changed note: – → The big disk"). A repeated message is one card with a counter. The bell shows the last 50 of this session.
- **Pages open without a reload**, with a skeleton when the hub is slow. A button shows that it works, then a check mark or a shake; new and deleted rows appear and leave softly. All of it respects "reduce motion".
- **Live data.** Traffic speed of the network, of locations and keys every second. One light stream (about 0.3% of a CPU core, only while the panel is on screen) sends what changed, and a page is read again only when something on the hub changed, not every 5 seconds. Without the stream pages are read every 15 seconds.
- **Pages open faster.** The agent runs a compiled copy of `wgctl`, so a command it runs takes about half the time. When the hub's data changes the panel forgets what it had read, so a refreshed page never shows old numbers.
- **History database**: rows live in the primary key, the file is about half the size and the write every minute no longer reads the whole table. An existing file is converted at the first use; an older `wgctl` can still use it after a rollback.
- The check for a broken tunnel costs far less: it no longer starts `wgctl` every 10 seconds.
- **A new logo** in the menu, the browser tab, on the sign-in page and on the SSO home page. The theme follows the device unless you choose another.
- **Undo a deletion.** A deleted site or TCP service has an "Undo" button for 7 seconds instead of a question before it, and `wgctl site restore NAME` / `wgctl tcp restore NAME` work for 10 minutes. It comes back with everybody who had access. Keys and users still ask first.
- **Access page**: "not saved yet" while there are changes, and after saving the page reads the hub again and compares every changed cell; it says "Saved and verified" only when all of them match, otherwise it names what differs.
- **Lists**: tables sort by a click on a heading, long lists of sites and keys have a search; both survive the background refresh.
- **Network map and charts**: pointing at a place dims the rest, traffic runs along the links that carry some right now, charts are drawn softly when you change the period or a line, the overview shows the last minute of traffic.
- **Lighter**: the styles are 12 KB instead of 45 KB, Basecoat is gone.
- **Sessions end by themselves**, also in a background tab: when the time set in Settings → Panel is over, and when the WireGuard tunnel was lost or connected again (moving to another network counts too). The tab goes to the sign-in page, which says why; without a connection it removes the data from the screen. A minute before the end for inactivity there is a "Stay signed in" button.
- **Back to the same page** after signing in again.
- The side menu shows the panel's real login instead of always "admin".

## 1.17.0

- **Signing in to the panel depends on where you are.** With a WireGuard admin key or from a pinned admin device of a location a passkey (Touch ID, YubiKey) is enough; login, password and a code stay as the spare way. From the rest of a location that may open the panel: login, password and a second factor, which may be a passkey. The login is checked now; it is `admin` until you change it in Settings → Panel or with `sudo vpnadmin login`.
- **A TOTP code alone no longer signs in**, and "Remember this device for 30 days" is gone. Critical actions are confirmed as before, with a passkey or a code.
- **Sessions work only from the address of the sign-in**: a stolen cookie is useless elsewhere. After switching between the VPN key and a location's network you sign in again.
- **Lockouts** grow from 15 minutes to 1 and 4 hours, and failures from a location's network cannot close the sign-in for admin keys.
- **Notifications** name the key or device; the first sign-in from a new address and a password sign-in where a key was enough are critical. The sign-in page shows the panel's real address.
- **Sign-in audit.** An unusual code no longer tells a right password from a wrong one; a flood of requests from a location cannot stop a passkey sign-in; a session opened with a key alone ends when its address loses admin rights; removing a sign-in key ends the other sessions; wrong current passwords count towards ending the session. A right password with a wrong code is reported to the admins as critical. `vpnadmin` over SSH and the panel no longer overwrite each other's changes.
- **Sign-in page**: links stand out, larger fields and buttons on phones (iOS no longer zooms in).
- **Devices of a location.** A device behind a location's router can now have its own sites and panel access without a WireGuard key: the location page, *Location devices*, or `wgctl location device-add|device-set|device-check|device-conf|device-rm`. The hub knows it by its address, so the address must first be pinned to it on the router, and you confirm that when adding it. MikroTik commands are shown: a static lease, a static ARP entry and an exception from NAT.
- **The address is checked, not assumed.** `https://device-check.<domain>` shows which address the hub sees. A device can be made an admin only after the hub has seen its own address; a new address removes the check and the panel access. A pinned address never opens the hub's SSH.
- Devices are rows of the Access matrix and appear in "who has access" and visits. Until you add a device nothing changes. The firewall rule for them is in the `wgctl_tcp` chain (`sudo wgctl tcp setup`, once, if it was never run).

## 1.16.2

- **Routes to location networks.** Adding a location or changing its networks now also updates the routes on the hub. Until now they appeared only when `wg0` was restarted, so a new location was "ok" but sites and TCP services behind its router did not open. Removed networks lose their route at once. A missing route is added the next time wgctl applies the configuration (`sudo wgctl render`). Nothing changes in who may reach what: the hub still forwards nothing. With `Table = off` in `wg0.conf` wgctl leaves the routes alone.

## 1.16.1

- **Festive home page**, from 24 December to 7 January in the hub's time zone: falling snow, a blue and yellow garland, snow on the cards, an embroidered star for a logo, a winter village, a greeting for the day and the days left to the New Year. `wgctl monitor` puts it on, changes it at midnight and takes it off by itself. Still no scripts and nothing from other hosts, light and dark, no motion when the device asks for less. `wgctl sso portal --festive off` turns it off.

## 1.16.0

- **Second factor per user.** `wgctl sso user set NAME --2fa on|off`, or the button in the user's card. It is off for new users, whatever their role, and covers sites and OIDC applications alike. Nothing changes on upgrade: until the first use every admin is asked for a second factor, as before. The first change moves the `two_factor` rule in `/etc/authelia/configuration.yml` from `group:admin` to the service group `group:2fa` (a copy is kept, the result is validated, a refused configuration is rolled back), today's admins keep their second factor, and Authelia restarts once. After that a switch only rewrites the users file. Turning it off in the panel needs a code. Rules that wgctl does not recognise are not touched: it says what to change by hand.
- **A visit straight to the sign-in page** goes to the home page (when `wgctl sso portal` is on) and returns there after the password. Authelia used to show its second-factor screen to everybody who came without an address to return to.
- **Look of the sign-in page**: `wgctl sso look --theme auto|light|dark|grey|oled --logo hub|none|-`, or Settings, SSO. This is what Authelia lets change; the file `/etc/authelia/wgctl-look.yml` is loaded after its own configuration. `--reset` removes it.
- **Home page** in the panel's look: its font and logo, public sites and sites via VPN in separate groups, a link to the user's own Authelia settings (password, TOTP, passkeys).

## 1.15.0

- **Access is one matrix**: keys, locations, SSO users and groups against sites, TCP services and OIDC applications. A cell flips one right, on SSO sites it is a role; the button next to a name flips the whole row or column. What will change is listed next to the matrix, each change can be taken back, and everything is applied in one batch. Without JavaScript the matrix is a plain form, as before.
- **OIDC applications next to sites.** An application can be linked to an SSO site (`wgctl sso oidc client set APP --site SITE`): the same people enter both, and one cell gives both. An application that runs at the address of an SSO site but has a list of its own is pointed out, with the users who can open the site but are refused by the application (`access_denied`).
- An application without a site has its own column. `wgctl access apply` takes `"apps": {"grafana": {"add": ["bob"], "rm": ["*"]}}`. Opening an application to everyone who signed in needs a code, like a site.
- Authelia restarts only when the people who may enter an application really change; the panel warns before it.
- A site that controls an application keeps its SSO and cannot be deleted until the application is unlinked (`--site none`); an unlinked application keeps the people it had.
- "Check access" also shows whether the application of the site lets the user in.

## 1.14.0

- **Live pages.** An open page re-reads its data in the background (every 5 s while somebody is at it, every 30 s otherwise, less often when the hub answers slowly, not at all in a hidden tab) and only what changed is touched: scroll position, open dialogs and typed text stay. Changed values flash, a thin bar shows loading, the dot next to the name pulses on each read and turns into a red ring when the panel does not answer. Range tabs, filters and "Show more" change the data without a page load.
- A background read never does more than an ordinary GET under the session. When nobody has touched the page for a minute it does not prolong the session (`X-Refresh: idle`), so the idle timeout still works.
- **Forms open in dialogs**: adding and editing locations, keys, sites, services, users, OIDC applications and settings. An error is shown inside the dialog and what was typed stays; codes, QR codes, router commands and new backup codes open in a dialog too. Confirming with a code or a key touch works as before. Without JavaScript every form is on the page, as in 1.13.
- **Button colours by meaning**: green adds and enables, blue extends, downloads and shows, orange edits, pauses and reissues, red disables, blocks and deletes, black saves.
- **Interactive charts**: crosshair with values (shared by the charts of a page), zoom by dragging, hiding a series, arrow keys, totals or min/avg/max in the legend. Drawn by the panel's own script; without JavaScript the server's SVG stays.
- Overview: no "Issue key" and "Add site" buttons, every site on the network map is named and linked (also the sites on devices), the server and SSO users cards changed places.
- Locations: a table with state, last handshake, networks, VPN and outside address, sites and services, traffic and the last 24 hours. `location list --json` has `rx` and `tx`.
- Settings open at once: sections are read when first shown, and the Signal group list, which made the page wait for `signal-cli` on every visit, is read in the background and kept for 10 minutes. `/settings?full=1` shows everything on one page.
- Access check: the key owner hint is shown only for VPN sites without SSO, where it matters.
- `wgctl-agent` no longer writes plain successful reads to the journal; changes, failures, refusals and slow calls are logged as before.

## 1.13.0

- Home page (`wgctl sso portal on`) on the per-site access model: a user sees the SSO sites where they hold a grant (their own, through an SSO group or "everyone who signed in"), the public sites and the VPN sites that a key they own opens (a key with several owners counts for each of them). Technical sites (`--home off`), external backends and the sign-in portal stay off. Unlike 1.x, an SSO site the user may enter is shown even when none of their keys reaches it (it is marked "via VPN"). Each SSO card shows the user's role and groups on that site.
- Home page in the panel's look (Basecoat): light by default, dark when the device asks for it, phone layout; still one self-contained page per user, no scripts and nothing loaded from other hosts.
- Upgrade check from 1.7: `tests/test_upgrade_17.py` takes a hub set up and rendered by wgctl 1.7.0 (`tests/data/hub-1.7`, rebuilt by its `make.py`), lets today's wgctl migrate it and checks that every right stays: WireGuard peers, the nftables TCP chain, which keys reach which site, and which SSO user Caddy lets through with which groups (a small evaluator of the generated Caddy matchers); the home pages keep every site they showed. It also runs install.sh's upgrade steps with fake tools (python3-cryptography installed when missing, the agent socket enabled, the sudo rule removed or put back if sudo breaks without it) and checks that `wgctl-update` installs through `install.sh --upgrade`.
- CI: a new `upgrade` job installs v1.7.0 on a fresh Ubuntu 24.04 VM, adds SSO users, allow lists and a key owner, upgrades in place with this version and checks the migrated state, the unchanged WireGuard config, a valid Caddy config, the agent socket, no sudo rule (vpnadmin cannot `sudo` any more) and that the panel's account reaches wgctl through the agent.
- `tools/screenshots.py`: the 2.0 pages (Overview, Access, a site with SSO, sign-in with a passkey, phone) with demo SSO users, grants, key owners and two demo sign-in keys; `--docs` renders the README set in light and dark into `docs/img`, `--browser` takes a Chromium of your own. New and refreshed pictures in `docs/img`.

## 1.12.0

- **The panel has no sudo any more** (#6). A small root service, `wgctl-agent` (`wgctl-agent.socket` on `/run/wgctl/agent.sock`, group `vpnadmin`, 0660, plus `wgctl-agent.service`), runs `wgctl` for the panel: one JSON request per connection (`{"argv", "stdin", "timeout"}` → `{"rc", "stdout", "stderr"}`), callers checked with `SO_PEERCRED` (user `vpnadmin` and root only), argv checked against an allow-list of exactly the commands and options the panel uses (`access apply`, `site grant|revoke`, `config --panel-idle/--panel-max` included), no shell, size and time limits, every call and every refusal in the journal. `wgctl-agent check ARGV...` shows what the agent would say. Commands that need a terminal or change the server beyond VPN state (`sso --backend`, `tcp setup`, `ssh`, `backup init/restore`, `cloudflare`, ...) stay SSH-only.
- `wgctl` marks calls from the agent (`WGCTL_CALLER=panel`) and applies its own panel limits to them, as it did for `sudo` from `vpnadmin`.
- `vpnadmin.service` is now fully sandboxed: `NoNewPrivileges`, no capabilities, `ProtectSystem=strict` with only `/etc/vpnadmin` writable, `PrivateUsers`, `PrivateDevices`, `IPAddressAllow=localhost`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `MemoryDenyWriteExecute`, `SystemCallFilter=@system-service`. `systemd-analyze security vpnadmin` goes from 9.2 to about 1-2.
- Upgrade: `install.sh --upgrade` and `wgctl-update` install the agent, enable the socket, restart the panel and remove `/etc/sudoers.d/vpnadmin` (checked with `visudo -c` before and after). The panel unit and the sudo rule from before are kept with the rollback copy, and `wgctl-update --rollback` to an older version puts them back and stops the agent. `uninstall.sh` removes the agent. `templates/sudoers-vpnadmin` is gone.
- Authenticated Origin Pulls, the second part of #6, came in 1.7 (`wgctl cloudflare --aop on`).
- Docs: "The panel and wgctl-agent" in `security.md` (threat model, how to check the isolation).

## 1.11.0

- Panel: a new **Access** page with all rights in one place. *Keys and locations*: a matrix of keys and locations against sites and TCP services; automatic rights (public sites, SSH for admins, "all sites") are grey cells with a lock and the reason, a click on an "all sites" cell makes an exception; a switch hides the automatic cells, a search filters keys or sites. *Users and roles*: SSO users, SSO groups and "everyone who signed in" against SSO sites, a role per site (from the roles the site accepts, or "as in the profile") and the site's own groups; access through a group or "everyone" is shown; the VPN sites of the user's keys sit next to them. *Check access*: user + device (key or from the internet) + site gives "opens / will not open" with the steps (network, SSO role, key owner).
- Changes add up on the page and are sent as one JSON batch to `POST /access/apply`, which runs `wgctl access apply` (one check, one Caddy reload, nothing changes on an error). Giving the admin role on a site, opening a site to everyone who signed in, or a new standard role for a site needs a code, like making a site public. Without JavaScript the matrices work as plain forms.
- The temporary rights blocks are gone: the key page and the user page show the rights read-only with a link to the Access page (filtered); `/c/KEY/access` redirects there. The site page gets the SSO settings (accepted roles, own groups, what everyone who signed in gets) and a "Who has access" summary instead of the list of keys.
## 1.10.0

- Panel sign-in with **passkeys** (Touch ID, iCloud Keychain) and **YubiKeys** (FIDO2) through WebAuthn: "Sign in with a key" on the login page, no password, no username (discoverable credentials, `userVerification: required`, RP ID = the panel's domain). Several keys with a name, date added and last use; adding and removing a key needs a code or a touch of another key. Signatures ES256, EdDSA and RS256 are checked with `python3-cryptography`; CBOR is decoded by a small built-in decoder; the challenge, origin, RP ID, UV flag and signature counter are verified.
- Critical actions can be confirmed with a key touch ("With a key" next to every code field); the TOTP code stays as an alternative.
- Trusted devices: "Remember this device for 30 days" after a full sign-in. A signed HMAC cookie bound to the WG address of the admin key and to the account epoch; on such a device a key touch or a TOTP code is enough. Settings → Panel lists the devices with "Forget" and "Sign out everywhere".
- Session length is a setting now: idle timeout 30 min–24 h (default 4 h instead of 30 min) and maximum 1–30 days (default 7 days instead of 12 h), stored in `config.toml` (`[panel] session_idle_min`, `session_max_days`; `wgctl config --panel-idle MIN --panel-max DAYS`). Longer values need a code or a touch.
- `vpnadmin reset-keys` over SSH removes all passkeys and trusted devices and ends all sessions; `passwd` and `reset-totp` stay. Password + TOTP and backup codes keep working as the fallback.
- The log records how each sign-in happened (key, password and code, backup code, trusted device) and when keys are added or removed.
- `install.sh` installs `python3-cryptography` from apt (`--upgrade` and `wgctl-update` add it too). Without it the panel works as before with password + TOTP and says how to enable passkeys.

## 1.9.0

- Per-site SSO roles and groups: one user can have different roles on different sites. A site lists the standard roles it accepts (`wgctl site set NAME --sso-roles admin,user`, all three by default) and its own groups (`--sso-groups sound-editors,uploaders`); `wgctl site grant NAME USER|group:NAME|'*' --role admin|user|viewer|profile [--groups g1,g2]` and `wgctl site revoke NAME WHO` give and take them. Caddy lets through only users with a grant and, right after `forward_auth`, rewrites `Remote-Groups` for the backend to the role and groups of that site; `profile` keeps the portal's groups, for the roles the site accepts. Identity headers from the visitor are still dropped first. `site list --json` shows `sso_roles`, `sso_groups`, `sso_grants` (and `sso_allow` derived from them for older readers); `--sso-allow` keeps working and gives `profile` grants.
- Key owners: a key can have several owners and a user several keys. `wgctl set KEY --owners a,b|none`, `--owner-add`, `--owner-rm`; `--owner X` stays and replaces them all. `show`/`list --json` give `owners` and, for compatibility, `owner` (the first one). The home page counts every owner.
- `wgctl access apply [--dry-run]`: a JSON batch on stdin with sites of keys and locations, TCP service access, site roles, groups and grants, and key owners. The whole batch is validated first (strict shape, names and values), then applied with one Caddy/nftables rewrite; if Caddy refuses, the previous configs come back and nothing is saved. Returns a JSON summary. The panel may call it, and `site grant|revoke`.
- Upgrade: the first run converts the state to format 4. Per-site allow lists become grants so that everybody keeps exactly the access and `Remote-Groups` they had: listed users (or every managed user, for an empty list) get their current role and extra groups on the site, listed groups get `profile` grants, and an empty list with a hand-kept users file becomes `*`. A site that gets `--sso on` starts with `*` (everyone who signed in, as before). The state from before is kept in `/etc/wgctl/backup/state.json.before-v4`.
- Panel: key owners are added and removed one by one (several owners per key), the SSO block of a site reads the new grants.

## 1.8.0

- Panel: a new look on [Basecoat](https://basecoat.dev) (shadcn/ui components for plain HTML, MIT) with a light sidebar, light theme by default and a dark one behind a switch at the bottom of the sidebar (kept in the browser). Basecoat CSS 1.4.9 and an SVG sprite of the [Tabler Icons](https://tabler.io/icons) used (MIT) ship in `share/static`, no Node and no build step; `tools/icons.py` rebuilds the sprite. The CSP stays `default-src 'self'` without inline scripts or styles.
- Panel navigation: Overview, Locations, WG keys, Sites, Services, SSO users, Access, Settings.
  - Overview is read only: state cards, the network map, sites with their state, SSO users, the server (load, services, backups, updates) and the log with category filters and "show more".
  - WG keys (`/keys`, `/keys/new`): the key cards and filters moved here from the overview. The key page no longer edits site rights; "Change access" opens them on `/c/KEY/access` until the Access page arrives.
  - Sites and Services are separate pages; TCP services live on `/services`.
  - Access (`/access`) is a placeholder for now and points to the places where access is changed today.
  - Settings groups Panel (password, backup codes, sessions), VPS (backups, updates, services and load from the former Server page), SSO (home page and the OIDC applications from Users → Applications), Notifications, Keys and Language.
- Old addresses redirect: `/log` → `/#log`, `/server` → `/settings#vps`, `/apps` → `/settings#sso`, `/new` → `/keys/new`, `/?f=…` → `/keys?f=…`. `/apps/ID` stays.
- Quick search (⌘K / Ctrl+K, or the Search button): pages, keys, sites, services, locations and users from a new `GET /api/search` (needs a panel session).
- Messages after an action are toasts; without JavaScript they stay at the top of the page. A mobile menu works without JavaScript as well.

## 1.7.0

- OIDC: Authelia as the sign-in for sites and applications outside the VPN (Cloudflare Access, Grafana, own projects). `wgctl sso oidc on|off` creates the signing keys and loads wgctl's `/etc/authelia/oidc.yml` through a systemd drop-in; `wgctl sso oidc client add|set|rm|list` manages clients: redirect URIs, `--cloudflare TEAM` for Cloudflare Access, `--public` for apps without a server, `--allow` users and groups, a new secret. Secrets are shown once and stored as PBKDF2 digests. Each client gets its own policy: admins with a second factor, everyone else with a password, others refused when an allow list is set. Every change is validated with `authelia validate-config` and rolled back if Authelia refuses it; Authelia restarts (all SSO users sign in again).
- Panel: Users → Applications (OIDC): turn on (with a code), add Cloudflare Access or an application, the endpoints and Cloudflare settings to copy, who may sign in, a new secret and deleting (with a code).

## 1.6.3

- Fix: a user added in the panel (or a changed password) could not sign in until Authelia was restarted. The new users file appeared owned by root for a moment; Authelia reloads it exactly then, could not read it and ignored the later change of group. The file now gets Authelia's group before it replaces the old one, and wgctl waits out Authelia's 0.5 s reload pause between two quick changes. The group is `[sso] group` in config.toml (default `authelia`).

## 1.6.2

- Fix: the panel could not run `wgctl sso` (Users page returned an internal error, SSO state was missing on site pages). The panel may now run `sso` status, `sso portal` and `sso user list|import|add|set|rm|reset-2fa`; changing the portal address (`sso --backend`) stays SSH-only.
- Home page: `wgctl site set NAME --home off` keeps technical sites (APIs, data intake, webhooks) off it; the site itself keeps working. In the panel: a checkbox in the site settings and in the add form, and a "not on home page" mark on the cards.
- Home page: sites reached through the VPN get their own card colour (green with a dot), public ones stay white.

## 1.6.0

- SSO users managed by wgctl: `wgctl sso user import|add|set|rm|reset-2fa|list`. wgctl writes Authelia's `users.yml` (PBKDF2-SHA512 from the standard library; passwords only on stdin), Authelia reloads it without a restart. `reset-2fa` removes TOTP and WebAuthn devices through `authelia storage` as the authelia user.
- Per-site allow lists: `wgctl site set NAME --sso-allow user,group:NAME|none`, enforced by Caddy right after `forward_auth` (an `expression` matcher on Remote-User / Remote-Groups); others get a "No access" page. Changing them never restarts Authelia.
- Roles for SSO users: `--role admin|user|viewer` (one per user, `user` by default). The role reaches Authelia and the services as a group of the same name (Remote-Groups), so every service can map it to its own roles; the documented Authelia rules ask only admins for a second factor. Import maps existing `admins` / `viewers` groups to roles.
- Key owners: `wgctl set KEY --owner USER|none`.
- Personal home page on the domain itself: `wgctl sso portal on|off` publishes the apex through Cloudflare; after SSO sign-in every user gets their own generated page (public sites, SSO sites they may enter, VPN sites of their keys). Only `/` is served and always the signed-in user's own page.
- Panel: a Users section (add, password set or generated, groups, disable, reset second factor and delete with a code, keys, SSO sites) and the home page switch; "who may enter" on the SSO section of a site page.
- Panel, Sites: an SSO section on the site page (turn on; turning off needs a fresh code like making a site public), a warning when the sign-in portal has no site yet, and a note on the portal's own page. The add form also takes paths, SSO and external backends. Filters on the list (public, VPN, SSO, external, not responding) and SSO / external / paths marks on the cards.

## 1.5.0

- Single sign-on for sites: `wgctl site set NAME --sso on|off` puts a site (VPN and public path, also with `--paths`) behind `forward_auth` to an SSO portal on the VPS, by default `127.0.0.1:9091` (`wgctl sso [--backend 127.0.0.1:PORT]`). Identity headers `Remote-User`, `Remote-Groups`, `Remote-Email`, `Remote-Name` sent by the visitor are removed before the check, so only the portal sets them. Not for `--external` sites or the portal's own site. `site list` marks such sites `[SSO]`. Setup of Authelia as the portal: docs/en/sso.md, template `templates/authelia-configuration.yml.example`.

## 1.4.0

- External backends: `wgctl site add NAME https://api.example.net --external` makes a VPN-only site that proxies to a service in the internet, so a server without its own exit can reach an API through the hub. Host name and https only, the certificate is always verified, `Host` is the backend's own, `X-Forwarded-*` and Cloudflare headers are dropped, the site can never be made public and is not part of "all sites" (only an explicit `wgctl grant`). Ordinary backends still accept IPv4 addresses only.
- `wgctl-update` accepts "y" typed on a Ukrainian or Russian keyboard layout (`н`, `нуі`) at its prompt; before, it quietly answered "Nothing changed". `ні` stays a no.
- `wgctl site set NAME --paths "/api/*,/hook/*"`: only these paths reach the site's backend (public and VPN path); everything else gets the hub's 404 and never leaves the VPS. `none` forwards the whole site again. Also a field on the site page of the panel. Useful when the backend lives elsewhere (behind WireGuard) and the hub should only receive webhooks and API calls.
- `wgctl cloudflare --aop on` shows the hint about the token permission only when Cloudflare refuses, not every time.

## 1.3.0

- Authenticated Origin Pulls for public sites: `wgctl cloudflare --aop on|off|renew`. wgctl creates its own CA (`/etc/wgctl/aop`, root-only), uploads a 2-year client certificate to Cloudflare (zone-level), turns AOP on and makes Caddy require that certificate on public sites only (the VPN path is unchanged). After turning it on, wgctl checks that a public site still answers through Cloudflare and that a direct connection without the certificate is refused; if not, Caddy goes back to the previous config. The daily report warns 30 days before the certificate expires. The Cloudflare token needs Zone → SSL and Certificates → Edit for this.

- Caddy runs in a systemd sandbox (`/etc/systemd/system/caddy.service.d/hardening.conf`): it may write only `/var/lib/caddy` and `/var/log/caddy`, the rest of the system is read-only, no home directories or devices, and only the capabilities the Caddy package gives it. `systemd-analyze security caddy` goes from 8.8 to 1.9. Caddy also starts without `--environ`, which printed the Cloudflare API token into the journal at every start. `install.sh` (and so `sudo wgctl-update`) restarts Caddy once to apply it and removes the file again if Caddy does not come up.
- `wgctl-geo.service`, which downloads and parses the DB-IP and Tor lists as root, is sandboxed the same way (writes only `/var/lib/wgctl`, `/var/log`, `/run`): 9.6 → 2.2.
- The panel (`vpnadmin.service`) gets a light sandbox that keeps its `sudo wgctl` working: private `/tmp`, no home directories, no new namespaces, realtime or setuid/setgid files. CI runs `sudo wgctl` under the same settings to check it.
- TCP service files `/etc/wgctl/tcp/*.env` are written root-only (0600); existing ones are fixed on the next change.

## 1.2.0

- SSH to servers for admins: `wgctl set KEY --ssh on|off|PORT` on a key with the server role creates the TCP service `KEY-ssh` to the device's own address, open to every key with the admin role (computed from roles, so new admins get in and former ones lose access at once). Removed when the key leaves the server role or is revoked; follows `move` and `rename`. Nothing is forwarded between keys. In the panel: an "SSH for admins" switch (with the port) on the page of a server key.
- TCP services: `--admins on|off` on `wgctl tcp add/set` opens a service to all admin keys. The panel shows admin keys as always allowed on such services.

## 1.1.0

- Key roles: `admin` (panel, SSH, may have all sites), `server` (hosts sites, no auto-revoke) and `client` (explicit sites only, guests). Each role has its own address range, by default `.10–.19`, `.20–.50` and `.51–.250` (`[roles]` in `config.toml`); new keys get an address from their range. `wgctl add/set --role`; `--admin` is the admin role. `*` (all sites) is now for admin keys only. Existing keys get a role automatically.
- `wgctl move NAME [--ip N]`: a new address in the role's range; sites and TCP services hosted on the device follow it.
- `wgctl rename NAME NEW`: keys, address and config stay; history and TCP permissions follow the new name.
- Key names may contain `_` (`macbook_m2`); site and location names stay DNS labels.
- Panel: role on key cards and in Overview filters, a role choice when issuing a key, a "Role and name" section on the key page (change role, move, rename), role-coloured device rings and a legend on the map.
- `wgctl ssh`: SSH to the hub follows panel access. `sudo wgctl ssh setup` replaces the world-open SSH rule in `/etc/nftables.conf` (or a hand-written one) with the chain `wgctl_ssh`, which wgctl keeps equal to the panel list (admin keys, locations with `--panel on`) plus `wgctl ssh allow` extras. Refuses to cut off the current session or leave nobody allowed; `wgctl ssh off` reverts.

## 1.0.1

- Panel login asks only for the password and a code (there is one account anyway).
- Keys with "all sites" (and locations with "all sites") can now lose a single site: untick them on the site page, or `wgctl deny KEY SITE`. New sites still reach them automatically; `grant` gives the site back. Public sites stay open to everyone.
- Overview map: sites hosted on the VPS itself have their own "This VPS" planet; device labels no longer overlap site labels.

## 1.0.0 — first public release

A WireGuard + Caddy hub that gives each device access to chosen services behind your routers, without opening ports at home.

Access

- Keys: one WireGuard config per device with its own list of sites (`*` = all), guest keys for a few hours, expiry dates, auto-revoke after 60 days without connections, key rotation reminders, admin keys that may open the panel.
- Sites by name (`nas.example.org`) with a wildcard certificate via Cloudflare DNS; a per-site allow-list of VPN addresses. Backends only by IPv4 address: in a location's network, on a device with a key, or on the VPS itself.
- Public sites through Cloudflare (proxied, port 443 open to Cloudflare only); per-site access log modes `full | hide-path | off` and `--log-skip`.
- TCP services (SSH, RDP, …) through the hub with `systemd-socket-proxyd`, per key.

Locations

- Your own list of locations (any router with WireGuard), managed from the CLI and the **Locations** page of the panel.
- Router configs as MikroTik commands, OpenWrt `uci` commands or a WireGuard file; new router keys; sites for the whole location network; `location adopt` for routers set up by hand.
- Location networks must be private IPv4 ranges that overlap neither the VPN, another location nor the VPS's own networks.

Panel (`vpnadmin`)

- One account: password + TOTP, backup codes; a fresh code for sensitive actions; strict CSP, CSRF, `__Host-` cookies.
- Overview with an orbital network map and **First steps** for a new hub; key, site, location, log, server and settings pages with charts.
- English and Ukrainian, switchable on the Settings page.
- The panel user can run only the `wgctl` commands the panel needs (enforced by `wgctl` itself).

Monitoring and notifications

- New country or provider, Tor, impossible travel, double activity (a copied config); flags never block automatically.
- Signal: the group gets info and warnings, admins also get critical events privately; emoji, event time, links to the panel; daily report.
- VPS health: disk, memory, updates, reboot, services, certificate, backups; visit journal from Caddy's access log; 90 days of history.

Operations

- `install.sh` (asks before each step, `--domain=` for unattended setup), `uninstall.sh` (keeps data unless `--purge`).
- `sudo wgctl-update`: shows the changes, backs up, installs the latest GitHub release, checks the services; `--check`, `--to`, `--rollback`. The Server page and the daily report say when a release is out.
- Encrypted daily backups with age; restore only of known paths, with owners.

Upgrading from the private 3.x versions: see [docs/en/install.md](docs/en/install.md#from-3x-before-the-public-release).
