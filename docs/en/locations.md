# Locations: connecting your routers

A **location** is any router that keeps a WireGuard tunnel to the hub and lets the hub reach the services behind it: a home, an office, a summer house, your parents' flat. You name them yourself; nothing is predefined. By default up to 8 locations get addresses `.2`–`.9` of the VPN subnet; Settings → *Keys* → *Address ranges* gives them more numbers. A location never gets an address outside its range.

![Location page](../img/location.png)

**In the panel:** Locations → *Add location* (a name in Latin letters, a title, the networks behind the router, a code from the app). The location page then shows the router config as MikroTik commands, OpenWrt commands or a WireGuard file; afterwards it needs a code again, because it contains the router's private key.

**From SSH:**

```bash
sudo wgctl location add home --title Home --networks 192.168.1.0/24
```

The command prints ready RouterOS 7 commands for MikroTik and saves a standard WireGuard config (`/etc/wgctl/clients/location-home.conf`). For other routers:

```bash
sudo wgctl location conf home --format openwrt   # uci commands
sudo wgctl location conf home --format wg        # a WireGuard file for any router
```

The router always dials out to the hub (`persistent-keepalive`), so **no ports need to be open at home**. On the hub the location's peer gets `AllowedIPs = 10.77.0.2/32, 192.168.1.0/24`; on the router the hub's peer gets only `10.77.0.1/32`.

Networks must be private IPv4 ranges that do not overlap the VPN, another location or the VPS's own networks.

**Same addresses.** If two locations have the same network (often `192.168.1.0/24`), the hub refuses and suggests a free one: change the network on one of the routers, or give only the addresses you need, e.g. `192.168.1.20/32`, if they do not repeat. If a clash appears later (e.g. Docker with such a network was added on the VPS), the page of the location and `wgctl location list` show it.

| Command | What it does |
|---|---|
| `wgctl location list` | all locations with their state |
| `wgctl location set home --networks 192.168.1.0/24,192.168.2.0/24 --title "Home" --note "…"` | change networks, title, note |
| `wgctl location set home --sites nas,photos` | sites the whole location network may open (see step 4 below) |
| `wgctl location set home --panel on` | the location network may open the panel |
| `wgctl location rename home flat` | another short name; keys, address and networks stay |
| `wgctl location reissue home` | new router keys (the old config stops working) |
| `wgctl location rm home` | delete the location |
| `wgctl location adopt home` | a router added by hand to `wg0.conf` before wgctl managed locations: take it over (keys stay) |

## MikroTik (RouterOS 7)

Before any change: make a backup and turn on **Safe Mode** (Ctrl+X in the terminal, or the Safe Mode button in WinBox), so a mistake rolls back when the session drops.

```
/system backup save name=before-wgctl
```

### 1. Tunnel and firewall

Paste into the router's terminal all the commands that `wgctl location add` or the config page of the panel showed. They are safe to run again. They:

- create the interface `wg-hub` with a key, an address and the hub as the only peer;
- close the router itself from the tunnel (`wgctl: no router management from the tunnel`);
- let the hub reach only the addresses and ports of your sites and [TCP services](tcp-services.md), and the members of [networks](networks.md) only the network of the location;
- drop the rest from the tunnel (`wgctl: nothing else from the tunnel`).

Check:

```
/interface wireguard peers print detail
```

`last-handshake` should be a few seconds; on the hub `sudo wgctl status` shows the location as fine. Turn Safe Mode off (Ctrl+X again) only after you have checked that WinBox/SSH to the router works.

### 2. After a new site, service or network rule

The router lets in only the ports it knows, so update its firewall. There are no keys in these commands:

```bash
sudo wgctl location rules home
```

The same in the panel: the page of the location → *MikroTik firewall* → *Show commands*. Old rules with the comments `wgctl: …` are replaced, other rules of the router do not change.

### 3. Optional: devices with their own firewall

Some services (Windows RDP, some NAS apps) accept only clients from the local network. Either allow `10.77.0.1` in that device's firewall, or let the router present the hub as a local address:

```
/ip firewall nat add chain=srcnat src-address=10.77.0.1 dst-address=192.168.1.0/24 action=masquerade comment="wgctl: hub as a LAN address"
```

### 4. Optional: open the sites from the home network without a key

Devices at home can reach `https://nas.example.org` through the router, which then appears to the hub as `10.77.0.2`:

```
/ip firewall nat add chain=srcnat dst-address=10.77.0.1 out-interface=wg-hub action=masquerade comment="wgctl: LAN to hub sites"
```

```bash
sudo wgctl location set home --sites nas,photos   # sites the whole home network may open (also on the location page)
sudo wgctl location set home --panel on           # only if the home network may open the panel too
```

### 5. Optional: a single device with rights of its own

Without a key of their own all devices of a location look like one router to the hub. A single device can have its own sites and panel access if the hub sees its real address.

**Pin the address to the device on the router first** (a static DHCP lease). The hub knows the device only by its IP: if the router gives this address to another device, that one gets its access too.

```bash
sudo wgctl location device-add home laptop --ip 192.168.1.20 --pinned   # --pinned: I confirm that the address is pinned
```

The same in the panel: the location page → *Devices the hub recognises* → *Add device*. Both show MikroTik commands that:

1. make the DHCP lease static;
2. add a static ARP entry: the router answers this address only at the MAC of the pinned device;
3. add a NAT exception (`action=accept`) **above** the rule from step 4, so that the address reaches the hub unchanged.

On another router do the same by hand: a static lease, and no masquerading for `192.168.1.20 → 10.77.0.1`.

Then open `https://device-check.<domain>` on the device: the page shows which address the hub sees. If it is `192.168.1.20`, check it on the hub (the "Check" button in the panel):

```bash
sudo wgctl location device-check home laptop
sudo wgctl location device-set home laptop --sites nas,photos   # its own sites, whatever the location may open
sudo wgctl location device-set home laptop --admin on           # the panel; only after device-check
sudo wgctl location device-rename home laptop studio           # another name; the address and rights stay
```

An address is weaker than a WireGuard key: someone on the same network can fake both the IP and the MAC. So such a device gets no access to the hub's SSH, and a new address removes the check and the panel access. For full trust give the device a key of its own. The hub's firewall rule for these devices lives in the `wgctl_tcp` chain; if the panel asks for it, run `sudo wgctl tcp setup` once.

### 6. Optional: turn on a PC remotely

A device of the location can have a **Turn on** button (Wake-on-LAN). On the device's page find **Waking**, press **Set up** and enter:

- the MAC address of the PC's wired network card;
- one free address in the location's network, for the whole location. No device may use it and DHCP must not hand it out.

The page then shows the commands to run once on the MikroTik router. They tie the free address to the MAC address `FF:FF:FF:FF:FF:FF`, so a
packet from the hub to that address reaches everybody in the network, and let the hub ping the PC to see whether it is on.
Only the hub may send there, and only to UDP port 9.

On the PC: connect it by cable, turn on Wake-on-LAN in the BIOS, in Windows allow the network card to wake the PC (only with a magic packet)
and turn off Fast startup. The PC must keep power: a socket that is switched off cannot be woken.

If the PC does not wake, first check that it wakes from another computer in the same network. Some RouterOS versions may refuse a static ARP
entry with this address; then the signal does not get out of the router.

## OpenWrt

Paste the output of `sudo wgctl location conf home --format openwrt` into an SSH session on the router (or take the commands from the location page in the panel). It creates interface `wghub` with the keys, the hub as the only peer and `allowed_ips = 10.77.0.1/32`. Then in LuCI → Network → Firewall create a zone `wghub` with input **reject**, forward **reject**, and a traffic rule: from zone `wghub`, source `10.77.0.1`, to `lan`, TCP, the ports you need → accept.

## Other routers (pfSense, Linux, …)

Import `sudo wgctl location conf home --format wg` as a WireGuard interface (it already contains the keys, `Endpoint`, `AllowedIPs = 10.77.0.1/32` and keepalive). Then apply the same policy as above:

- drop everything from the tunnel to the router itself (input);
- forward from the tunnel only `src 10.77.0.1` → your LAN, TCP, the needed ports;
- drop all other forwarded traffic from the tunnel.

For a Linux box with nftables:

```
table inet wgctl_location {
  chain input   { type filter hook input priority 0;   iifname "wg-hub" ct state established,related accept; iifname "wg-hub" drop; }
  chain forward { type filter hook forward priority 0; iifname "wg-hub" ct state established,related accept;
                  iifname "wg-hub" ip saddr 10.77.0.1 ip daddr 192.168.1.0/24 tcp dport { 80, 443, 5000 } accept;
                  iifname "wg-hub" drop; }
}
```

and enable forwarding (`net.ipv4.ip_forward=1`).

## Troubleshooting

| Symptom | Check |
|---|---|
| `Location home  no contact` | Router clock and DNS, `endpoint-address`/port, UDP 51820 allowed on the VPS (`sudo nft list ruleset`). |
| Handshake fine, site shows "Site temporarily unavailable" | The router forward rule (port list), the backend address, the device's own firewall (step 3). `curl -v http://192.168.1.10:5000` from the hub. `ip route get 192.168.1.10` on the hub must show `dev wg0`; if not, run `sudo wgctl render`. |
| Site page says "This device has not been granted access" | Give the key the site: `sudo wgctl grant my-phone nas` or tick it in the panel. |
