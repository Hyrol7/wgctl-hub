# Signal notifications

wgctl sends notifications through [signal-cli](https://github.com/AsamK/signal-cli) from a dedicated phone number (the *sender*). Without it everything works; messages wait in a queue for 24 hours and then are dropped.

What is sent:

| To | What |
|---|---|
| the group chat of the admins | everything about the hub: keys, locations, sites, security, the server, the daily report 📊, backups 💾 |
| each user | only about their own device, at the phone number of its key |

Nothing for admins goes to a private chat. **While there is no group, admin notifications go to nobody**: they stay in the journal, and the panel says so on the Overview. An admin gets private messages only as an ordinary user, when their number stands in a key.

The journal keeps every event regardless of these settings.

## 1. Install signal-cli

Follow the [signal-cli installation guide](https://github.com/AsamK/signal-cli#installation) (the native Linux build needs no Java). Put the binary at `/usr/local/bin/signal-cli` and create a system user that owns its data:

```bash
sudo useradd --system --home /var/lib/signal-cli --shell /usr/sbin/nologin signal
sudo install -d -m 0700 -o signal -g signal /var/lib/signal-cli
```

## 2. Register the sender number

Use a number that can receive an SMS or call and is **not** used with another Signal app. Get a captcha token at <https://signalcaptchas.org/registration/generate.html>, then:

```bash
sudo -u signal signal-cli --config /var/lib/signal-cli -a +15550001111 register --captcha 'signalcaptcha://…'
sudo -u signal signal-cli --config /var/lib/signal-cli -a +15550001111 verify 123-456
```

## 3. Connect it to wgctl

```bash
sudo wgctl notify set --sender +15550001111 --admins +15551234567,+15557654321
sudo wgctl notify create-group "VPN"       # a group with the admins, used for general notifications
sudo wgctl notify test
sudo wgctl notify show
```

Changing the admins or the group needs a code from the app in the panel.

## 4. What, to whom, when

All of it is in the panel, Settings → *Notifications* and *Texts*:

- **The table of events** has a column for the group and one for users. The users column is the common set for everybody; an exception for one device is made on the page of its key. Anything can be turned off. Turning off sign-ins, failed sign-ins or changes of rights for the group needs a code, and the group is told about it.
- **Quiet hours** hold everything that is not critical; it comes after them in one message. Critical events come at once.
- **Repeats** of the same event within 5 minutes become one line with a counter.
- **The daily report** comes at the hour you choose (08:00 by default).
- **Texts**: every message has a text for the group and, where users get it, a text for the user. Words in braces, such as `{name}` or `{ip}`, are replaced with the data of the event; the page shows the message exactly as it will arrive and brings the standard text back. The test sends it to the group with examples instead of real data and the word "test" in the header.

From the command line: `sudo wgctl notify set --connect on|off --report on|off --users on|off`; `sudo wgctl notify show --json` prints everything, and `sudo wgctl notify apply` takes JSON from stdin, for example `{"rules": {"net": {"group": true}}, "quiet": {"on": true, "from": "23:00", "to": "07:00"}}`.

A key's phone number for personal messages: `sudo wgctl set iphone-olena --phone +15551234567`.

## Troubleshooting

- `wgctl notify show` displays the queue and the last error.
- `wgctl notify flush` sends the queue now; `wgctl notify clear` drops it.
- If Signal asks for a new captcha (rate limits), repeat registration with a fresh token.
