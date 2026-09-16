r"""Create the cloud-init NoCloud seed for the OpenHarmony build VM.

Why this exists: the OH build needs Ubuntu; this host has no Linux environment and
no admin rights, so the build VM is a stock Ubuntu cloud image under QEMU + WHPX
(both verified working). Cloud images ship with no usable console login, so the
guest is configured through a NoCloud seed - which cloud-init only auto-detects
when the filesystem carries the volume label CIDATA.

Two traps this script exists to avoid:
  * PowerShell 5.1 'Set-Content -Encoding utf8' writes a BOM, and a leading BOM
    stops cloud-init from recognising the '#cloud-config' header at all.
  * The Windows IMAPI2 COM path cannot be read back from PowerShell 5.1 (its
    IStream exposes no invokable Read), so the ISO is written with pycdlib.

Usage: python make_seed.py [vm_dir]   (default D:/oh-vm)
"""
import pathlib
import sys

import pycdlib

USER_DATA = """#cloud-config
hostname: ohbuild
manage_etc_hosts: true
users:
  - name: ohbuild
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    ssh_authorized_keys:
      - {pubkey}
ssh_pwauth: false
growpart:
  mode: auto
  devices: ['/']
resize_rootfs: true
runcmd:
  - [sh, -c, 'mkdir -p /build && echo ohbuild-ready > /var/log/ohbuild-ready.log']
"""

META_DATA = """instance-id: ohbuild-01
local-hostname: ohbuild
"""


def write_text(path: pathlib.Path, text: str) -> None:
    # UTF-8 without BOM, LF endings: cloud-init parses the header byte-exactly.
    path.write_text(text, encoding="utf-8", newline="\n")


def build(vm_dir: pathlib.Path) -> None:
    pubkey_path = vm_dir / "id_ed25519.pub"
    if not pubkey_path.is_file():
        raise SystemExit("missing ssh public key: " + str(pubkey_path))
    # Read as bytes and keep only "algorithm base64": ssh-keygen appends a
    # "user@host" comment encoded in the system code page, and this machine's user
    # name contains non-ASCII characters, so the file is not valid UTF-8 (measured:
    # UnicodeDecodeError at byte 0xc7 in a 97-byte .pub).
    parts = pubkey_path.read_bytes().split()
    if len(parts) < 2:
        raise SystemExit("unparsable ssh public key: " + str(pubkey_path))
    pubkey = parts[0].decode("ascii") + " " + parts[1].decode("ascii")

    seed_dir = vm_dir / "seed"
    seed_dir.mkdir(parents=True, exist_ok=True)
    write_text(seed_dir / "user-data", USER_DATA.format(pubkey=pubkey))
    write_text(seed_dir / "meta-data", META_DATA)

    out_iso = vm_dir / "seed.iso"
    if out_iso.exists():
        out_iso.unlink()
    iso = pycdlib.PyCdlib()
    # Rock Ridge as well as Joliet: Linux reads the ISO9660 names (USERDATA.;1) unless
    # a usable extension is present, while cloud-init looks for plain "user-data".
    iso.new(interchange_level=3, joliet=3, rock_ridge="1.09", vol_ident="CIDATA")
    for name in ("user-data", "meta-data"):
        iso.add_file(
            str(seed_dir / name),
            iso_path="/" + name.upper().replace("-", "") + ".;1",
            joliet_path="/" + name,
            rr_name=name,
        )
    iso.write(str(out_iso))
    iso.close()
    print("seed written: " + str(out_iso) + " (" + str(out_iso.stat().st_size) + " bytes, label CIDATA)")


if __name__ == "__main__":
    build(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\oh-vm"))
