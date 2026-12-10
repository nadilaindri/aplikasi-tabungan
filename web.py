#!/usr/bin/env python3
"""Jalankan Aplikasi Tabungan versi web untuk pengembangan di komputer sendiri.

Cara pakai:
    python3 web.py
    python3 web.py --port 8080
    python3 web.py --db /path/lain/tabungan.db
    python3 web.py --host 0.0.0.0      # bisa diakses dari jaringan lokal

Tidak perlu install apa pun: hanya modul bawaan Python.

CATATAN: ini server pengembangan. Untuk production jalankan lewat gunicorn:
    gunicorn app:aplikasi --bind 0.0.0.0:8000
Lihat bagian "Deploy ke production" di README.md.
"""

import argparse
import errno
import sys

from tabungan.wsgi import HOST_DEFAULT, PORT_DEFAULT, jalankan


def main():
    parser = argparse.ArgumentParser(
        description="Aplikasi Tabungan (web, server pengembangan)")
    parser.add_argument("--port", type=int, default=PORT_DEFAULT,
                        help="port server (default {})".format(PORT_DEFAULT))
    parser.add_argument("--host", default=HOST_DEFAULT,
                        help="alamat yang didengarkan (default {})".format(
                            HOST_DEFAULT))
    parser.add_argument("--db", default=None, help="lokasi file database SQLite")
    args = parser.parse_args()

    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print("PERINGATAN: server dibuka ke jaringan ({}) tanpa HTTPS.\n"
              "         Password dikirim apa adanya. Pakai hanya di jaringan "
              "yang kamu percaya.\n".format(args.host), file=sys.stderr)

    try:
        jalankan(args.port, args.db, host=args.host)
    except OSError as err:
        if err.errno == errno.EADDRINUSE:
            print(
                "Port {} sudah dipakai program lain. Coba port lain:\n"
                "  python3 web.py --port {}".format(args.port, args.port + 1),
                file=sys.stderr,
            )
            return 1
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
