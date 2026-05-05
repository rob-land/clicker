# Flatpak packaging

## One-time setup: generate Python dependency modules

`python3-deps.json` is NOT committed — generate it before building.

### Install the generator (once)

```sh
pip install --user flatpak-pip-generator requirements-parser
```

Note: pip installs the binary as `flatpak_pip_generator` (underscores).

### Install the GNOME 50 runtime and SDK

For x86_64 (local install/testing):
```sh
flatpak install flathub org.gnome.Platform//50 org.gnome.Sdk//50
```

For aarch64 (phone/ARM target, building on x86_64):
```sh
flatpak install flathub org.gnome.Platform/aarch64/50 org.gnome.Sdk/aarch64/50
```

### Generate python3-deps.json

**Important:** use `org.gnome.Sdk` (not Platform) — pip3 is only in the SDK.

For x86_64:
```sh
~/.local/bin/flatpak_pip_generator \
  --runtime='org.gnome.Sdk//50' \
  --requirements-file=requirements.txt \
  --output build-aux/flatpak/python3-deps
```

For aarch64 (cross-build for phone):
```sh
~/.local/bin/flatpak_pip_generator \
  --runtime='org.gnome.Sdk/aarch64/50' \
  --requirements-file=requirements.txt \
  --output build-aux/flatpak/python3-deps
```

Running inside the correct arch SDK causes pip to resolve pre-built wheels
for that architecture automatically, including compiled packages like
`cryptography` and `cffi` which would otherwise fail if pulled as source.

---

## x86_64 build (local install)

```sh
flatpak-builder --install --user _flatpak build-aux/flatpak/land.rob.Clicker.json
flatpak run land.rob.Clicker
```

Clean rebuild:
```sh
flatpak-builder --install --user --force-clean _flatpak build-aux/flatpak/land.rob.Clicker.json
```

---

## aarch64 build (phone / ARM target, built on x86_64)

### Prerequisites

Install QEMU user-mode emulation (needed to run aarch64 binaries on x86_64):

Fedora/RHEL:
```sh
sudo dnf install qemu-user-static
sudo systemctl start systemd-binfmt
```

Debian/Ubuntu:
```sh
sudo apt install qemu-user-static binfmt-support
sudo systemctl restart systemd-binfmt
```

Arch:
```sh
sudo pacman -S qemu-user-static
sudo systemctl start systemd-binfmt
```

Verify: `cat /proc/sys/fs/binfmt_misc/qemu-aarch64` should show `enabled`.

### Build

```sh
# 1. Generate aarch64 Python deps (see above)

# 2. Build into a local repo
flatpak-builder \
  --arch=aarch64 \
  --repo=repo \
  --force-clean \
  _flatpak_aarch64 \
  build-aux/flatpak/land.rob.Clicker.json

# 3. Export a self-contained bundle file
flatpak build-bundle \
  --arch=aarch64 \
  repo \
  clicker-aarch64.flatpak \
  land.rob.Clicker
```

### Install on the phone

Copy the bundle to the phone:
```sh
scp clicker-aarch64.flatpak user@phone-ip:~/
```

On the phone:
```sh
# Ensure the runtime is present
flatpak install flathub org.gnome.Platform/aarch64/50

# Install the bundle
flatpak install --user ~/clicker-aarch64.flatpak

# Run
flatpak run land.rob.Clicker
```

Or simply open the `.flatpak` file in a file manager / GNOME Software.
