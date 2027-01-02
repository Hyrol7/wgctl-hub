# Networks: direct access between keys and locations

Without networks devices see only the sites and services of the hub, not each other. A network joins the keys and locations you choose: they connect directly, by their own addresses, and the hub lets through only what a rule allows.

- A new network is closed: members do not see each other until there are rules.
- A rule says who may start a connection, to whom and on which ports. "One way": only the first side starts, replies always pass. "Both ways": either side may start.
- A key or a location can be in several networks. Networks are apart; a separate rule joins them. A location in two networks does not become a passage between them: the hub looks at the real sender and receiver of every connection.
- Sites, services and the Access page work as before. Nothing changes for those who are in no network.

## One-time setup

If the hub was installed before 1.29.0, run this once on the VPS:

```bash
sudo wgctl net setup
```

It shows the changes in `/etc/nftables.conf` and asks for confirmation. New installations already have this chain.

## Create a network

In the panel: **Networks → New network**, choose the members, then **Add rule**. The same in a terminal:

```bash
sudo wgctl net add office --title "Home and office" --members laptop,home,shop
sudo wgctl net rule office laptop home --ports any            # the laptop sees the whole home network
sudo wgctl net rule office laptop home/nas --ports files,ping # or just one device of a location
sudo wgctl net rule office home shop --ports 445 --both       # two locations, both ways
sudo wgctl net list
```

| Command | What it does |
|---|---|
| `wgctl net set office --add phone --rm shop` | add or remove members; the rules of a removed one are deleted |
| `wgctl net turn 3 both` | direction of rule 3: `one` or `both` |
| `wgctl net unrule 3` | delete a rule; open connections are cut as well |
| `wgctl net rule office laptop cam --to-net store --ports 80` | a rule between two networks |
| `wgctl net rule office laptop phone --ports rdp --for 2h` | a rule for a time: `30m`, `2h`, `7d` or `day` (until the end of the day); then it goes away by itself |
| `wgctl net pause office`, `wgctl net resume office` | close access by all rules of a network and open it again; rules and configs stay |
| `wgctl net traffic --range 7d` | how much data each rule carried and who was refused |
| `wgctl net check laptop home/nas 445` | whether a connection passes and by which rule |
| `wgctl net rename office work`, `wgctl net rm office` | another name, deletion |

Ports: `22`, `53/udp`, `8000-8100`, the presets `ssh`, `rdp`, `files`, `web`, `ping`, or `any`. A side of a rule: a key, a location (`home`, its whole network), a device of a location (`home/nas`) or `'*'`, everyone in the network.

## The map on the overview

Once there is a network, the map on the overview page shows who is in which network, arrows of the allowed connections and their traffic: now, for a day or for a week. "Circle" brings back the view with the hub in the middle.

- Click a **network** to see it alone, pause it or resume it.
- Click a **key or a location** to see its connections, add a rule or check its access to somebody else.
- Click an **arrow** to see a chart, change the direction or delete the rule.
- **Refused attempts** show who tried to connect to whom, and on which port, during the last day. A rule for them is one click away.
- **Unused rules** had no traffic for 30 days: perhaps they are no longer needed.

The hub counts only the amount of data, never its content. History is collected from the update to 1.30.0 on.

## Update a member's config

An ordinary config sends only the hub's address into the tunnel. With the first rule a member needs the addresses of the others too. The panel marks such members "Update config", and this command shows what to change:

```bash
sudo wgctl net conf laptop
sudo wgctl net done laptop     # once it is changed on the device
```

**A key.** In the WireGuard app change the one line `AllowedIPs`, or import the config again. It is needed again only when a rule connects the key with a new location.

**A location on MikroTik.** Turn Safe Mode on and paste the commands from `wgctl net conf home`. They change `allowed-address`, add routes, allow traffic from the members in the firewall and turn address translation off for it. They are safe to run again: earlier rules with the comment `wgctl: net` are replaced.

**Another router.** Change `AllowedIPs`, add routes to the networks through the tunnel, allow forwarding between them and your LAN, and do not translate addresses (NAT) towards the tunnel.

When a member leaves a network, its access closes at once. The config does not have to change.

## Good to know

- **Same addresses.** If a laptop is on a foreign Wi-Fi with the same numbers as a location (e.g. `192.168.1.0/24`), local devices there may be out of reach while the tunnel is on. That is why a config gets only the networks of locations a rule connects the key with.
- **The same PC at home.** If a key is on a PC that is itself in that location, do not give it rules to the location: its local traffic would go through the hub.
- **A device of a location as the one who connects** must be verified by the hub (the device's page, "Check"), because the hub knows it only by its address. It can receive connections without that.
- **The device's own firewall** has to allow the connection too: Windows, for example, does not answer a ping from another network by default.
- **A rule for a time** closes within a minute after its end, together with open connections.
- **Going back to 1.29.** That version does not know pauses and time limits: paused networks would open and rules for a time would become permanent. Delete such rules first.
- Traffic inside one location does not pass the hub, so rules do not apply to it.

## Security

The hub forwards packets only from the tunnel into the tunnel, and only while there is at least one rule: the internet and the VPS itself cannot be reached this way. There is no general permission for "already open" connections: every packet is checked against a rule, so a disabled key or a deleted rule cuts the access at once. After a reboot forwarding is turned on only when the firewall is already in place.
