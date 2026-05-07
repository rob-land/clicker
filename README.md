# Clicker

A native GNOME remote control application for Roku, Android TV, Google TV,
and Apple TV streaming devices.

---

## Features

- **Auto-discovery** — finds Roku devices via SSDP multicast and Android TV,
  Google TV, NVIDIA Shield, and Apple TV devices via mDNS (requires
  `pip install zeroconf`)
- **Manual add** — add any device by IP address and protocol if auto-discovery
  does not find it
- **Persistent last device** — remembers the last connected device across
  sessions using GSettings; reconnects automatically on launch
- **Full remote layout**
  - Power button
  - Volume up / down / mute (Roku TVs and Android TV)
  - Back, Home, Options
  - D-pad with OK centre button; long-press for auto-repeat
  - Play/Pause, Rewind, Fast Forward, Instant Replay
  - Channel Up / Down, Search
  - On-screen keyboard dialog for text input
  - Number pad (hidden behind a toggle button to save screen space)
- **Channels tab** — browse and launch installed channels/apps
  - Roku: full channel list with icons fetched from the device
  - Android TV / Google TV: curated list of common streaming apps
  - Apple TV: full app list via pyatv (not tested)
- **Adaptive layout** — works on 320 px phone screens (Phosh, Librem 5,
  PinePhone) and scales up naturally on desktop
- **GNOME HIG** — built with GTK4 and libadwaita; respects the system
  dark/light mode and accent colour
- **Pairing dialogs** — guided PIN-based pairing for Android TV and Apple TV
  with clear error messages

### Supported devices

| Device | Protocol | Prerequisites |
|--------|----------|---------------|
| Roku | ECP over HTTP | None — works out of the box |
| Android TV / Google TV / NVIDIA Shield | Android TV Remote v2 | `pip install androidtvremote2` |
| Apple TV (Not tested) | pyatv (`atvremote` CLI) | `pip install pyatv` |

## How it was made

> ⚠️ **Honest disclosure**: Every line of code in this project was written
> by [Claude.ai](https://claude.ai) (Anthropic's AI assistant). I apologise
> in advance for the AI slop. Pull requests that fix the inevitable weird
> decisions are very welcome.

---

## Requirements

### Runtime

- Python 3.10+
- GTK 4.6+ / libadwaita 1.2+
- PyGObject (`python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`)

### Python libraries

```sh
pip install androidtvremote2 zeroconf pyatv
```

### Build tools

- meson ≥ 0.62
- ninja

---

## Building from source (system install)

```sh
tar xzf clicker.tar.gz
cd clicker

meson setup _build --prefix=/usr
cd _build
ninja
sudo ninja install
```

Launch from the app grid or run `clicker` in a terminal.

To uninstall:

```sh
cd _build
sudo ninja uninstall
```

### Development run (no install)

```sh
meson setup _build
cd _build
ninja
meson devenv
clicker
```

Or with debug output:

```sh
clicker --debug
```

---

## Building a Flatpak (x86\_64)

### 1. Install prerequisites

```sh
# GNOME 50 runtime
flatpak install flathub org.gnome.Platform//50 org.gnome.Sdk//50

# Flatpak pip dependency generator
pip install --user flatpak-pip-generator requirements-parser
```

### 2. Generate Python dependency manifest

```sh
cd clicker
~/.local/bin/flatpak_pip_generator \
    --runtime='org.gnome.Sdk//50' \
    --requirements-file=requirements.txt \
    --output build-aux/flatpak/python3-deps
```

### 3. Patch any source tarballs (if needed)

Some packages (e.g. `cryptography`) may be resolved as source tarballs that
require Rust to build. The included helper script replaces them with
pre-built wheels automatically:

```sh
python3 fix-flatpak-deps.py build-aux/flatpak/python3-deps.json
```

### 4. Build and install

```sh
flatpak-builder --install --user _flatpak build-aux/flatpak/land.rob.Clicker.json
```

### 5. Run

```sh
flatpak run land.rob.Clicker
# or with debug output:
flatpak run land.rob.Clicker --debug
```

### Rebuild after code changes

```sh
flatpak-builder --install --user --force-clean _flatpak build-aux/flatpak/land.rob.Clicker.json
```

---

## Building a Flatpak for aarch64 (ARM phones)

This produces a self-contained `.flatpak` bundle that can be copied to and
installed on a phone running Phosh or another ARM Linux distribution.

### 1. Install QEMU user-mode emulation

**Fedora / RHEL:**
```sh
sudo dnf install qemu-user-static
sudo systemctl start systemd-binfmt
```

**Debian / Ubuntu:**
```sh
sudo apt install qemu-user-static binfmt-support
sudo systemctl restart systemd-binfmt
```

**Arch:**
```sh
sudo pacman -S qemu-user-static
sudo systemctl start systemd-binfmt
```

Verify: `cat /proc/sys/fs/binfmt_misc/qemu-aarch64` should print `enabled`.

### 2. Install the aarch64 GNOME 50 runtime

```sh
flatpak install flathub org.gnome.Platform/aarch64/50
flatpak install flathub org.gnome.Sdk/aarch64/50
```

### 3. Generate aarch64 Python dependency manifest

```sh
~/.local/bin/flatpak_pip_generator \
    --runtime='org.gnome.Sdk/aarch64/50' \
    --requirements-file=requirements.txt \
    --output build-aux/flatpak/python3-deps
```

Patch source tarballs if needed:

```sh
python3 fix-flatpak-deps.py --arch aarch64 build-aux/flatpak/python3-deps.json
```

### 4. Build into a local repo

The build runs aarch64 binaries under QEMU emulation — expect it to take
several minutes.

```sh
flatpak-builder \
    --arch=aarch64 \
    --repo=repo \
    --force-clean \
    _flatpak_aarch64 \
    build-aux/flatpak/land.rob.Clicker.json
```

### 5. Export a bundle file

```sh
flatpak build-bundle \
    --arch=aarch64 \
    repo \
    clicker-aarch64.flatpak \
    land.rob.Clicker
```

### 6. Copy to the phone and install

```sh
scp clicker-aarch64.flatpak user@phone-ip:~/
```

On the phone:

```sh
# Ensure the GNOME 50 runtime is present
flatpak install flathub org.gnome.Platform/aarch64/50

# Install the bundle
flatpak install --user ~/clicker-aarch64.flatpak

# Run
flatpak run land.rob.Clicker
```

Alternatively, open the `.flatpak` file in a file manager or GNOME Software
and it will prompt to install.

#### Note: postmarketOS firewall

Discovery uses mDNS (UDP/5353) and SSDP (UDP/1900). On stock postmarketOS
the default `nftables` ruleset has `policy drop` on the input chain and
no allowance for either, so device discovery returns nothing. Add the
following drop-ins (tested on postmarketOS edge):

```sh
# Allow inbound mDNS (Apple TV, Android TV / Google TV)
sudo tee /etc/nftables.d/60_mdns.nft >/dev/null <<'EOF'
table inet filter {
    chain input {
        iifname "wlan*" udp dport 5353 accept comment "mDNS"
    }
}
EOF

# Allow SSDP unicast replies (Roku discovery)
sudo tee /etc/nftables.d/61_ssdp.nft >/dev/null <<'EOF'
table inet filter {
    chain input {
        iifname "wlan*" udp sport 1900 accept comment "SSDP responses"
    }
}
EOF

sudo nft -f /etc/nftables.nft
```

The SSDP rule keys on `sport 1900` because Roku's M-SEARCH replies are
unicast back to the client's ephemeral port and therefore aren't tracked
by conntrack as related to the original multicast query.

---

## Debugging

Pass `--debug` to print verbose output to stderr:

```sh
# System install
clicker --debug 2>&1 | tee clicker.log

# Flatpak
flatpak run land.rob.Clicker --debug 2>&1 | tee clicker.log
```

Debug output includes event loop lifecycle, all Android TV pairing steps,
keypress dispatching, and full exception tracebacks.

---

## Project structure

```
clicker/
├── meson.build                        Root build configuration
├── build-aux/flatpak/
│   └── land.rob.Clicker.json          Flatpak manifest
├── requirements.txt                   Python runtime dependencies
├── fix-flatpak-deps.py                Helper: replace tarballs with wheels
├── data/
│   ├── meson.build
│   ├── land.rob.Clicker.gresource.xml GResource manifest
│   ├── land.rob.Clicker.gschema.xml   GSettings schema
│   ├── land.rob.Clicker.desktop.in
│   ├── land.rob.Clicker.metainfo.xml.in
│   ├── icons/
│   └── ui/                            GTK4 UI template files
│       ├── window.ui
│       ├── discovery-page.ui
│       ├── remote-page.ui
│       ├── apps-page.ui
│       ├── help-overlay.ui
│       ├── android-tv-pairing-dialog.ui
│       └── apple-tv-pairing-dialog.ui
├── src/
│   ├── clicker.in                     Launcher script (processed by meson)
│   ├── const.py.in                    Build-time paths (processed by meson)
│   ├── debug.py                       Debug logging (--debug flag)
│   ├── main.py                        Entry point
│   ├── application.py                 Adw.Application subclass
│   ├── window.py                      Main window
│   ├── async_loop.py                  Shared asyncio background loop
│   ├── devices/
│   │   ├── base.py                    DeviceProtocol, StreamingDevice, BaseClient
│   │   ├── roku.py                    Roku ECP client
│   │   ├── android_tv.py              androidtvremote2 client
│   │   └── apple_tv.py                pyatv client
│   ├── discovery/
│   │   ├── ssdp.py                    Roku SSDP multicast discovery
│   │   └── mdns.py                    mDNS discovery via python-zeroconf
│   └── pages/
│       ├── discovery_page.py
│       ├── remote_page.py
│       ├── apps_page.py
│       └── dialogs/
│           ├── android_tv_pairing.py
│           └── apple_tv_pairing.py
└── po/                                Translations (currently none)
```

---

## License

GPL-3.0-or-later
