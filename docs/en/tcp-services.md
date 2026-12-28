# TCP services: SSH, RDP, VNC and others

Not everything is a web site. A **TCP service** maps a port on the hub to a host:port behind a location, for chosen keys, locations or their devices only:

```
laptop ──► 10.77.0.1:2201 ──(systemd-socket-proxyd)──► 192.168.1.20:22
```

## One-time setup

```bash
sudo wgctl tcp setup
```

It installs two systemd template units (`wgctl-tcp@.socket`, `wgctl-tcp@.service`) and makes sure `/etc/nftables.conf` jumps to the `wgctl_tcp` chain (the installer's firewall already does). Run it in an SSH terminal: it shows the changes and asks for confirmation.

The proxy runs as a throw-away `DynamicUser` with a strict sandbox, listens only on the hub's VPN address, and is reachable only from the keys you allow (an nftables rule per service).

## Adding a service

```bash
sudo wgctl tcp add nas-ssh 192.168.1.20:22          # gets the first free hub port from 2201
sudo wgctl tcp add laptop-rdp 192.168.1.30:3389 --port 2389
sudo wgctl tcp allow nas-ssh work-laptop
sudo wgctl tcp list
```

Then, from the allowed device with the tunnel on:

```bash
ssh -p 2201 user@nas-ssh.example.org        # the name resolves to 10.77.0.1 like any site
```

For RDP connect to `laptop-rdp.example.org:2389`.

Other commands: `wgctl tcp set NAME --target 192.168.1.21:22`, `wgctl tcp deny NAME KEY…`, `wgctl tcp rm NAME`, `wgctl tcp restore NAME` (bring back a deleted one within 10 min). A disabled or revoked key loses access immediately.

### Access for a location or its device

A service can be given not only to a key but also to the whole network of a location or to one device in it:

```bash
sudo wgctl tcp allow nas-ssh office           # every device behind the router of office
sudo wgctl tcp allow nas-ssh office/laptop    # only this device
sudo wgctl tcp deny nas-ssh office
```

In the panel the cells of the locations on the Access page do the same.

- Access for a location covers the devices that the hub sees under the address of the router (the NAT rule in [locations](locations.md)). A device added to the location separately has rights of its own: give the service to the device itself.
- A device gets a service only after its address is checked. If the address changes, access closes until the next check.
- Everyone who joins the network of a location gets what the location has. For SSH and RDP it is safer to give access to a key or to one device.
- The router of the location where the service runs has to allow the port of the target (see [Router](#router)).

## SSH to servers for admins

To let all your admin keys (role `admin`) SSH into a device with the `server` role without granting them one by one:

```bash
sudo wgctl set raspberry-pi --ssh on        # or --ssh 2222 if sshd listens elsewhere
ssh -p 2201 user@raspberry-pi-ssh.example.org
```

In the panel, the "SSH for admins" switch on the page of a server-role key (section "Role and name") does the same.

wgctl creates the service `<key>-ssh` with the target `key address:22`. Access is computed from roles every time: a new admin gets it at once, and a key that loses the admin role, is disabled or revoked loses it. The service goes away when the server stops being a server, is revoked, or with `--ssh off`; it survives `wgctl move` and `wgctl rename`. Traffic between keys is still never forwarded.

Any other service can get the same "all admins" access: `wgctl tcp add nas-ssh 192.168.1.20:22 --admins on` or `wgctl tcp set nas-ssh --admins on|off`. Single keys (`wgctl tcp allow`) are added on top of the admins.

## Router

The location's firewall must let the hub reach the target port (add `22`, `3389`, `5900`… to the forward rule from [locations](locations.md)). The target sees connections from `10.77.0.1` (or from the router's LAN address if you use the optional source NAT) — allow that in the device's own firewall, e.g. the Windows Remote Desktop rule.

## Limits

- Hub ports 2201–2999; targets must be inside a location's networks or on a device with a key.
- The hub's own ports (SSH, 80, 443, Caddy admin, the panel) can never be targets.
- Up to 32 simultaneous connections per service.
