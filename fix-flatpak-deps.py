#!/usr/bin/env python3
"""
fix-flatpak-deps.py — Replace PyPI source tarballs in python3-deps.json
with pre-built wheels for a target architecture.

Usage:
    python3 fix-flatpak-deps.py [--arch aarch64] python3-deps.json

flatpak-pip-generator produces a nested module tree:
  {
    "name": "python3-deps",        <-- top-level wrapper module
    "modules": [
      {
        "name": "python3-cryptography",
        "sources": [               <-- tarballs are HERE, one level down
          { "url": "...cryptography-46.0.6.tar.gz" }
        ]
      }, ...
    ]
  }

The script walks this tree recursively, finds tarball sources from PyPI,
queries the PyPI JSON API for a matching pre-built wheel, and replaces the
source in-place.
"""

import argparse, json, re, sys, urllib.request
from pathlib import Path

_ABI_PREFERENCE = [
    "cp311-abi3",
    "cp38-abi3",
    "cp37-abi3",
    "cp313-cp313",
    "cp313-abi3",
    "cp312-cp312",
    "cp312-abi3",
    "cp311-cp311",
]


def _compatible_with_cp313(filename):
    """Return True if the wheel is usable by CPython 3.13."""
    # Strip .whl and split into (name, version, python, abi, platform) tags.
    stem = filename[:-4]  # remove .whl
    parts = stem.split("-")
    if len(parts) < 5:
        return False
    python_tag, abi_tag = parts[2], parts[3]
    # Pure-Python wheel (py3-none or py2.py3-none) — always compatible.
    if abi_tag == "none":
        return True
    # Stable ABI (abi3) — compatible if the python tag version <= 3.13.
    if abi_tag == "abi3":
        m = re.match(r"cp3(\d+)$", python_tag)
        if m and int(m.group(1)) <= 13:
            return True
        return False
    # CPython 3.13 exact — compatible.
    if python_tag == "cp313" and abi_tag == "cp313":
        return True
    # Anything else (PyPy, other CPython versions, etc.) — incompatible.
    return False


def pypi_wheels_for(name, version, arch):
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            data = json.loads(r.read())
    except Exception as exc:
        print(f"    WARNING: could not query PyPI for {name} {version}: {exc}")
        return []
    wheels = [u for u in data.get("urls", [])
              if u["filename"].endswith(".whl")
              and arch in u["filename"]
              and "linux" in u["filename"]
              and _compatible_with_cp313(u["filename"])]
    def rank(w):
        fn = w["filename"]
        for i, tag in enumerate(_ABI_PREFERENCE):
            if tag in fn:
                return i
        return len(_ABI_PREFERENCE)
    return sorted(wheels, key=rank)


def parse_tarball(source):
    url = source.get("url", "")
    if not url.startswith("https://files.pythonhosted.org/"):
        return None
    fn = url.split("/")[-1]
    if fn.endswith(".whl"):
        return None
    m = re.match(r"^([A-Za-z0-9_.-]+?)-(\d[^-]*)\.(tar\.gz|zip)$", fn)
    if not m:
        return None
    name = re.sub(r"[-_.]+", "-", m.group(1)).lower()
    return name, m.group(2)


def fix_sources(module, arch):
    count = 0
    for i, src in enumerate(module.get("sources", [])):
        result = parse_tarball(src)
        if result is None:
            continue
        name, version = result
        fn = src["url"].split("/")[-1]
        print(f"    tarball : {fn}")
        print(f"    querying: PyPI for {name} {version} {arch} wheel ...", end=" ", flush=True)
        wheels = pypi_wheels_for(name, version, arch)
        if not wheels:
            print(f"\n    WARNING : no {arch} wheel found — leaving tarball unchanged")
            continue
        best = wheels[0]
        print("found")
        print(f"    wheel   : {best['filename']}")
        module["sources"][i] = {
            "type": "file",
            "url": best["url"],
            "sha256": best["digests"]["sha256"],
        }
        count += 1
    return count


def walk(obj, arch, depth=0):
    total = 0
    if isinstance(obj, list):
        for item in obj:
            total += walk(item, arch, depth)
        return total
    name = obj.get("name", "<unnamed>")
    print("  " * depth + f"module: {name}")
    total += fix_sources(obj, arch)
    for sub in obj.get("modules", []):
        total += walk(sub, arch, depth + 1)
    return total


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("json_file")
    p.add_argument("--arch", default="aarch64")
    args = p.parse_args()

    path = Path(args.json_file)
    if not path.exists():
        sys.exit(f"Error: {path} not found")

    original = path.read_text()
    data = json.loads(original)

    print(f"Scanning {path} for {args.arch} tarball sources ...\n")
    replaced = walk(data, args.arch)

    if replaced == 0:
        print("\nNo tarballs needed replacing — nothing to do.")
        return

    backup = path.with_suffix(".json.bak")
    backup.write_text(original)
    print(f"\nBackup : {backup}")
    path.write_text(json.dumps(data, indent=2) + "\n")
    print(f"Patched {replaced} source(s) in {path}")
    print("\nDone. Re-run flatpak-builder now.")


if __name__ == "__main__":
    main()
