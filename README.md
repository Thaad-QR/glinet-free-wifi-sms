# Free WiFi with SMS codes for GL.iNet routers

A free community Wi-Fi hotspot that runs entirely on a GL.iNet router with a SIM.
A visitor joins the open network, enters a mobile number, and the router texts a one-time code **from its own SIM**.
No cloud, no SMS gateway, no subscription.

Built and tested on a **GL-E5800 (Mudi 7), firmware 4.10.4**.

| Visitor page | Admin page | Router screen |
|---|---|---|
| ![Visitor page](images/1-visitor-page-en.png) | ![Admin page](images/3-admin-page.png) | ![Router screen](images/4-mudi-screen.png) |

The visitor page is in Arabic and English:

![Visitor page in Arabic](images/2-visitor-page-ar.png)

All numbers and devices in the images are demo data.

## How it works for a visitor

1. Join the open network `Free WiFi`.
2. The sign-in page opens. Enter a mobile number.
3. The router sends a 6-digit code by SMS.
4. Enter the code. The internet opens and the page moves on to Google, so the phone's sign-in window gets out of the way.

## Limits

All of these are in `/etc/freewifi/config.json`.

| Setting | Default | Meaning |
|---|---|---|
| `session_minutes` | 30 | Length of a session |
| `session_mb` | 5120 | Data per session (5 GB). The session ends at whichever limit comes first |
| `sessions_per_day` | 1 | Sessions per number and per device each day |
| `sms_per_person_per_day` | 1 | Code messages per number each day |
| `sms_total_per_day` | 15 | Code messages per day in total. Protects the SIM balance |
| `code_minutes` | 5 | How long a code is valid |
| `code_tries` | 5 | Wrong codes allowed |
| `sim_slot` | 1 | SIM used to send the codes |
| `keep_sms` | true | Keep every sent code message in the router's SMS storage as a record |
| `ssid` | Free WiFi | Network name |

Counters start again every day.

## Admin views

- **Web panel page**, right under CLIENTS in the left menu, behind the normal admin login. It shows every visitor today: phone number, device name, MAC and IP, status (online, waiting for code, finished by time, finished by data), start time, time left and data used.
- **Router screen page** (optional, see below): online now, visitors today, codes used, and the latest visitors with time left and data used.

## How it works inside

- **No openNDS.** The portal uses its own nftables table, `inet freewifi`:
  - a set of allowed MAC + IP pairs, each with a kernel timeout;
  - a named quota per visitor.

  When time or data runs out, the kernel itself closes the session, even if the daemon is stopped. If the daemon stops, nobody new can get in.
- **`freewifid.py`** is a small Python daemon using only the standard library. It serves the portal page, sends SMS through the router's own SMS spool (`/etc/spool/sms/outgoing`), counts the daily limits and saves them across reboots. After a reboot an interrupted session continues with only the time and data that were left.
- **Guest isolation.** Visitors can reach the internet only. Blocked: the router's admin pages, the LAN, all private and carrier-internal ranges (`10/8`, `100.64/10`, `172.16/12`, `192.168/16`, `169.254/16` and more) and IPv6.
- It uses the router's existing guest network and guest Wi-Fi (`guest2g`, `guest5g`) and leaves your main Wi-Fi alone.

## Install

Copy the repository to a computer with `sh`, build the package, then copy it to the router:

```sh
sh package.sh
scp -O -r package root@192.168.8.1:/tmp/freewifi
ssh root@192.168.8.1
```

On the router:

```sh
cd /tmp/freewifi
sh install.sh --check     # runs every check, changes nothing
sh install.sh             # installs, switched OFF
freewifi test 5xxxxxxx    # turns it on for this one number only, for testing
freewifi on               # open to everyone
freewifi status
freewifi off
```

`install.sh` backs up `/etc/config/wireless` and `/etc/config/firewall` to `/root/freewifi-backup` first and undoes itself if any step fails.
To remove everything: `sh /usr/lib/freewifi/uninstall.sh`. Sent code messages are kept; unsent ones are removed.

### Admin pages

```sh
sh panel/package.sh
scp -O -r panel/package root@192.168.8.1:/tmp/fw-panel
ssh root@192.168.8.1 "sh /tmp/fw-panel/panel_install.sh"
```

This adds the web panel page, places it under CLIENTS, and restarts nginx. It backs up everything it changes to `/root/freewifi-backup/panel`.
To remove: `sh /root/freewifi-backup/panel/panel_uninstall.sh`.

The **router screen page** patches one exact build of a custom screen dashboard (`/root/dashboard/dashboard.py`). To include it, put that file in `panel/ref/` and set its checksum in `panel/build_dashboard.py`. Without it, the package installs the web page only.

## Other countries

Phone numbers are checked for Qatar: 8 digits starting with 3, 5, 6 or 7, country code +974. To change this, edit `normal_phone()` in `files/freewifid.py`, the `+974` prefix in `files/page.html`, and the number check in `files/freewifi`.

## Tests

```sh
python tests/test_service.py    # the daemon, with a pretend router
bash tests/test_install.sh      # install, on, off and uninstall against a pretend root
python tests/demo.py 8150 phone # the visitor page on your computer: phone | code | online
```

## Notes

- After a firmware upgrade, run the install again. Firmware upgrades remove the menu order script and the screen page.
- GL's own `wifi reload` always reports failure on this router even when it works. `freewifi` judges success by whether the guest radios are really broadcasting.
- Not yet confirmed on every phone: whether the phone's sign-in window closes by itself after the code. The redirect to Google makes it usable either way.

## License

MIT
