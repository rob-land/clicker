# Clicker — Quick start

A native GNOME remote control for Roku, Android TV / Google TV /
NVIDIA Shield, and Apple TV. Use your phone or desktop as the TV
remote without installing each manufacturer's own app.

## Install

```bash
flatpak install --user rob-land land.rob.clicker
```

## First-time setup

Launch Clicker. The **Discovery** page scans your local network
for compatible devices:

- **Roku** via SSDP multicast on port 1900.
- **Android TV / Google TV / Shield** via mDNS
  (`_androidtvremote2._tcp`).
- **Apple TV** via mDNS (`_companion-link._tcp` /
  `_mediaremotetv._tcp` / `_appletv-v2._tcp`).

Discovery runs for ~5 seconds, then stops. Hit the refresh button
in the header to scan again.

Tap a device. What happens next depends on its protocol:

- **Roku** — connects immediately. No pairing needed. Roku ECP
  trusts any client on the local network by default.
- **Android TV** — opens a pairing dialog. Your TV shows a PIN.
  Type it into Clicker. The two devices exchange TLS certificates
  and remember each other. Future connections from this Clicker
  install skip the PIN.
- **Apple TV** — opens a pairing dialog. The dialog walks you
  through `atvremote pair` interactively; your TV shows a PIN,
  you type it.

After successful pairing the **Remote** page appears.

## Daily use

The remote has the usual D-pad, OK, back, home, play/pause,
fast-forward / rewind, and volume controls. Power and channel
buttons only appear when the device reports it's a TV (rather
than a streamer) so the layout matches what the device actually
supports.

Specific to each platform:

- **Roku** — an **Apps** tab shows the installed Roku channels
  with their icons. Tap to launch.
- **Android TV** — the keyboard surfaces a `text` field; type and
  it forwards keystroke-by-keystroke. Faster than triple-tap
  D-pad text entry.
- **Apple TV** — the directional pad is the swipe surface of the
  Apple TV remote. Same controls otherwise.

## Switching devices

The header has a back arrow that drops you back to the discovery
list. Pick a different device → its remote replaces the current
one. Clicker remembers paired devices, so switching between two
Android TVs doesn't re-prompt for a PIN.

## Where things are kept

| What | Path |
| --- | --- |
| Android TV TLS certificates | `~/.var/app/land.rob.clicker/data/clicker/android_tv/` |
| Apple TV pairing credentials | `~/.var/app/land.rob.clicker/data/clicker/apple_tv/` |
| Last-used device (auto-reconnect on launch) | GSettings (`land.rob.clicker`) |
| Logs | `~/.var/app/land.rob.clicker/data/clicker/clicker.log` |

The pairing material is your half of a per-device crypto pair —
losing it means re-pairing that TV. Backups won't save you here
unless you back up `~/.var/app/land.rob.clicker/` specifically.

## Notable limits

- **Apple TV** support is included but lightly tested — the
  `atvremote` (pyatv) interactive pairing has been known to fail
  on tvOS updates. Open an issue with the dialog's status text if
  it errors out.
- **No DLNA / UPnP** — Clicker is a remote control, not a casting
  app. Use a dedicated app (e.g. `gnome-network-displays` or
  the Roku app's Play on Roku feature) if you want to fling
  media to the TV.
- **Roku ECP has no auth** — if you're worried about other devices
  on your network controlling your Roku, your network's the
  problem, not Clicker. (Same caveat applies to *any* Roku
  remote app.)
- **No translations** — `po/` exists but is empty.
