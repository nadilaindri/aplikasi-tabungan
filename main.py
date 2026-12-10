#!/usr/bin/env python3
"""Jalankan Aplikasi Tabungan (versi jendela / GUI).

Cara pakai:
    python3 main.py
    python3 main.py --db /path/lain/tabungan.db
"""

import argparse
import subprocess
import sys

# Tk versi lama (8.5 bawaan macOS) bisa langsung abort, bukan raise exception.
# Karena itu kesehatannya diperiksa dulu di proses terpisah supaya pesannya jelas.
_PROBE = "import tkinter; r = tkinter.Tk(); r.destroy()"


def tk_sehat():
    """(True, '') bila Tk bisa membuka jendela; (False, pesan) bila tidak."""
    try:
        hasil = subprocess.run(
            [sys.executable, "-c", _PROBE], capture_output=True, timeout=60
        )
    except Exception:
        return True, ""  # tidak bisa memeriksa; biarkan aplikasi mencoba sendiri
    if hasil.returncode == 0:
        return True, ""
    pesan = (hasil.stderr or hasil.stdout).decode("utf-8", "replace").strip()
    return False, pesan


def main():
    parser = argparse.ArgumentParser(description="Aplikasi Tabungan (GUI)")
    parser.add_argument("--db", default=None, help="lokasi file database SQLite")
    args = parser.parse_args()

    try:
        from tabungan.gui import jalankan
    except ImportError as err:  # tkinter tidak terpasang
        print("Gagal memuat antarmuka grafis: {}".format(err), file=sys.stderr)
        print("Pakai versi terminal: python3 cli.py", file=sys.stderr)
        return 1

    sehat, pesan = tk_sehat()
    if not sehat:
        print("Tkinter pada Python ini tidak bisa membuka jendela.", file=sys.stderr)
        if pesan:
            print("  Pesan Tk: {}".format(pesan), file=sys.stderr)
        print("\nPilihan:", file=sys.stderr)
        print("  1. Pakai versi terminal   : python3 cli.py", file=sys.stderr)
        print("  2. Pakai Python lain yang Tk-nya 8.6, contoh:", file=sys.stderr)
        print("     /opt/miniconda3/bin/python3 main.py", file=sys.stderr)
        return 1

    jalankan(args.db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
