# Pairing devices

Roku is plug-and-play; Android TV and Apple TV need a one-time
pairing handshake. Both store credentials on your computer and
auto-reconnect on subsequent launches.

## Android TV / Google TV / NVIDIA Shield

Uses the `androidtvremote2` library (the v2 Android TV remote
protocol — same as what Google's official remote app uses).

1. From the **Discovery** page, tap your TV.
2. The dialog walks through:
   - **Generating certificate** — Clicker creates a TLS keypair
     specifically for this TV (one-time, takes a second on the
     first pair).
   - **Pairing** — your TV displays a 6-digit PIN.
   - **Enter the PIN** — type it in the dialog, hit submit.
3. On success, Clicker dismisses the dialog and shows the remote.

If pairing fails:

- **PIN was wrong** — the dialog stays open. Try again with the
  current PIN (the PIN refreshes if it expires; check the TV).
- **"Pairing failed: …"** with some other text — the underlying
  error is in the message. Most often: the TV got into a weird
  state. Reboot the TV and try again.
- **TLS handshake errors** — almost always a corrupted cert
  store. Quit Clicker, delete
  `~/.var/app/land.rob.clicker/data/clicker/android_tv/`, relaunch.

The stored certs are scoped to this one Clicker install. Pairing
a different device (different computer, different user) means a
separate PIN dance.

## Apple TV

Uses the `atvremote` CLI from `pyatv`. The wrapper dialog hides
the CLI, but the underlying protocols depend on your tvOS
version:

- **tvOS 15+** — `companion-link` protocol, full-featured.
- **tvOS 14 and below** — `mediaremotetv` protocol, slightly
  reduced feature set.
- **Apple TV 2 / 3** — DMAP / Home Sharing protocol.

Clicker auto-picks the highest-priority protocol the device
advertises.

1. From **Discovery**, tap your Apple TV.
2. The dialog launches `atvremote pair`. The Apple TV shows a
   4-digit PIN.
3. Enter the PIN, hit submit. Pairing completes, dialog
   dismisses, remote appears.

Failure modes:

- **"atvremote not found"** — the Flatpak should bundle pyatv,
  but if running from source you need
  `pip install --user pyatv`. The dialog surfaces this clearly.
- **Pairing timed out** — pyatv's pair flow has a short window.
  Try again; the PIN on the TV will refresh.
- **Pairing rejected** — pyatv occasionally regresses against
  tvOS updates. Check the pyatv GitHub for current compatibility.

Stored credentials live under
`~/.var/app/land.rob.clicker/data/clicker/apple_tv/` keyed by the
device identifier. Delete that file to force re-pairing.

## Roku

No pairing. The Roku ECP API trusts anything on the same network
without authentication. SSDP discovery finds the device's HTTP
endpoint, and Clicker just starts sending button events. The
**Apps** tab queries `/query/apps` for the channel list.

## What "remembered" actually means

Clicker stores per-device credentials and reconnects on launch
to the most-recently-used device. The GSettings key
`active-device-id` is the pointer; the credential files keyed by
that ID are how the connection itself works.

Resetting Clicker entirely (so it acts like a fresh install):

```bash
flatpak run --command=sh land.rob.clicker -c '
  rm -rf ~/.var/app/land.rob.clicker/data/clicker/
  gsettings reset-recursively land.rob.clicker
'
```

That wipes both the credential cache and the GSettings state.
You'll re-pair every paired device on next launch.
