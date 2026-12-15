#!/usr/bin/env python3
"""Atur ulang password langsung dari server, tanpa email.

Jaring pengaman kalau SMTP belum disiapkan, email akun belum diisi, atau email
resetnya tidak sampai. Harus dijalankan oleh orang yang punya akses ke server
dan file databasenya.

Contoh:
    python3 reset_password.py --daftar               # lihat daftar akun
    python3 reset_password.py nadila                 # ganti password akun
    python3 reset_password.py nadila --tautan        # cetak tautan reset
    python3 reset_password.py nadila --db /data/tabungan.db
"""

import argparse
import sys
from getpass import getpass

from tabungan import reset as reset_db
from tabungan import sesi as sesi_db
from tabungan.auth import PANJANG_PASSWORD_MIN, cari_user, ganti_password
from tabungan.database import connect
from tabungan.utils import ValidasiError


def tampilkan_daftar(conn):
    baris = conn.execute(
        "SELECT username, nama, email, dibuat_pada FROM users ORDER BY id"
    ).fetchall()
    if not baris:
        print("(belum ada akun di database ini)")
        return
    print("{:<22} {:<26} {:<28} {}".format("USERNAME", "NAMA", "EMAIL", "DIBUAT"))
    for b in baris:
        print("{:<22} {:<26} {:<28} {}".format(
            b["username"], b["nama"], b["email"] or "-", b["dibuat_pada"]))


def main():
    parser = argparse.ArgumentParser(
        description="Atur ulang password pengguna langsung di server")
    parser.add_argument("username", nargs="?",
                        help="username atau email akun yang mau diatur ulang")
    parser.add_argument("--db", default=None, help="lokasi file database SQLite")
    parser.add_argument("--daftar", action="store_true",
                        help="tampilkan semua akun lalu keluar")
    parser.add_argument("--tautan", action="store_true",
                        help="cetak tautan reset (bukan mengganti password)")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000",
                        help="alamat dasar untuk merangkai tautan reset")
    args = parser.parse_args()

    conn = connect(args.db)
    try:
        if args.daftar:
            tampilkan_daftar(conn)
            return 0

        if not args.username:
            parser.error("sebutkan username, atau pakai --daftar")

        user = cari_user(conn, args.username)
        if user is None:
            print("Akun '{}' tidak ditemukan. Lihat daftar dengan --daftar".format(
                args.username), file=sys.stderr)
            return 1

        if args.tautan:
            token = reset_db.buat(conn, user["id"])
            menit = max(1, reset_db.UMUR_TOKEN_DETIK // 60)
            print("Tautan reset untuk {} (berlaku {} menit, sekali pakai):".format(
                user["username"], menit))
            print("{}/reset-password?token={}".format(
                args.base_url.rstrip("/"), token))
            print("\nJangan bagikan tautan ini ke siapa pun.")
            return 0

        print("Mengatur ulang password untuk: {} ({})".format(
            user["username"], user["nama"]))
        password = getpass(
            "Password baru (min {} karakter): ".format(PANJANG_PASSWORD_MIN))
        ulang = getpass("Ulangi password baru: ")
        if password != ulang:
            print("Password tidak sama. Dibatalkan.", file=sys.stderr)
            return 1

        try:
            ganti_password(conn, user["id"], password)
        except ValidasiError as err:
            print("Gagal: {}".format(err), file=sys.stderr)
            return 1

        sesi_dihapus = sesi_db.hapus_semua_milik(conn, user["id"])
        reset_db.batalkan_milik(conn, user["id"])
        print("[OK] Password diganti. {} sesi lama diputus.".format(sesi_dihapus))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
