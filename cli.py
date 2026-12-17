#!/usr/bin/env python3
"""Aplikasi Tabungan versi terminal (tanpa jendela).

Cara pakai:
    python3 cli.py
    python3 cli.py --db /path/lain/tabungan.db
"""

import argparse
import sys
from getpass import getpass

from tabungan import transaksi as trx
from tabungan.auth import PANJANG_PASSWORD_MIN, AuthError, Sesi
from tabungan.database import connect
from tabungan.utils import ValidasiError, format_uang

GARIS = "-" * 58


def tanya(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def menu_tamu(sesi):
    print("\n" + GARIS)
    print("APLIKASI TABUNGAN")
    print(GARIS)
    print("1. Login")
    print("2. Daftar akun baru")
    print("0. Keluar aplikasi")
    pilih = tanya("Pilih menu: ")

    if pilih == "1":
        username = tanya("Username: ")
        password = getpass("Password: ")
        try:
            user = sesi.masuk(username, password)
        except (AuthError, ValidasiError) as err:
            print("[GAGAL] {}".format(err))
        else:
            print("[OK] Selamat datang, {}!".format(user["nama"]))
    elif pilih == "2":
        nama = tanya("Nama lengkap: ")
        username = tanya("Username: ")
        password = getpass(
            "Password (min {} karakter): ".format(PANJANG_PASSWORD_MIN))
        ulang = getpass("Ulangi password: ")
        if password != ulang:
            print("[GAGAL] Password tidak sama.")
            return True
        try:
            user = sesi.daftar_lalu_masuk(username, password, nama)
        except (AuthError, ValidasiError) as err:
            print("[GAGAL] {}".format(err))
        else:
            print("[OK] Akun dibuat, selamat datang {}!".format(user["nama"]))
    elif pilih == "0":
        return False
    else:
        print("Menu tidak dikenal.")
    return True


def tampilkan_ringkasan(conn, user_id):
    info = trx.ringkasan(conn, user_id)
    print("Saldo          : {}".format(format_uang(info["saldo"])))
    print("Total masuk    : {}".format(format_uang(info["total_masuk"])))
    print("Total keluar   : {}".format(format_uang(info["total_keluar"])))
    print("Jumlah transaksi: {}".format(info["jumlah_transaksi"]))
    for orang in info["per_penabung"]:
        print("  - {:<10}: {}  ({} transaksi)".format(
            orang["nama"], format_uang(orang["saldo"]),
            orang["jumlah_transaksi"]))


def tampilkan_riwayat(conn, user_id, jenis=None):
    baris = trx.daftar(conn, user_id, jenis=jenis)
    if not baris:
        print("(belum ada transaksi)")
        return
    print("{:<5} {:<12} {:<8} {:<10} {:>16}  {}".format(
        "ID", "TANGGAL", "JENIS", "OLEH", "JUMLAH", "KETERANGAN"))
    for b in baris:
        tanda = "+" if b["jenis"] == trx.JENIS_MASUK else "-"
        print("{:<5} {:<12} {:<8} {:<10} {:>16}  {}".format(
            b["id"], b["tanggal"], b["jenis"], b["penabung"] or "-",
            tanda + format_uang(b["jumlah"]), b["keterangan"] or "-"))


def tanya_penabung():
    """Siapa yang menabung. Enter = yang pertama di daftar."""
    daftar = trx.PENABUNG
    pilihan = "  ".join(
        "{}. {}".format(nomor + 1, nama) for nomor, nama in enumerate(daftar))
    while True:
        jawab = tanya("Siapa ({})  [Enter = {}]: ".format(pilihan, daftar[0]))
        if not jawab:
            return daftar[0]
        if jawab.isdigit() and 1 <= int(jawab) <= len(daftar):
            return daftar[int(jawab) - 1]
        for nama in daftar:
            if jawab.lower() == nama.lower():
                return nama
        print("[GAGAL] Pilih salah satu: {}".format(", ".join(daftar)))


def catat(conn, user_id, jenis):
    penabung = tanya_penabung()
    jumlah = tanya("Jumlah (Rp): ")
    keterangan = tanya("Keterangan: ")
    tanggal = tanya("Tanggal YYYY-MM-DD (kosong = hari ini): ")
    try:
        trx.tambah(conn, user_id, jenis, jumlah, keterangan, tanggal,
                   penabung=penabung)
    except trx.SaldoKurangError as err:
        print("[PERINGATAN] {}".format(err))
        if tanya("Tetap catat walau saldo minus? (y/n): ").lower() != "y":
            print("Dibatalkan.")
            return
        try:
            trx.tambah(conn, user_id, jenis, jumlah, keterangan, tanggal,
                       izinkan_saldo_minus=True, penabung=penabung)
        except ValidasiError as err2:
            print("[GAGAL] {}".format(err2))
            return
    except ValidasiError as err:
        print("[GAGAL] {}".format(err))
        return
    print("[OK] Transaksi tercatat.")


def menu_pengguna(sesi):
    conn = sesi.conn
    user_id = sesi.user_id()

    print("\n" + GARIS)
    print("TABUNGAN {} (@{})".format(sesi.user["nama"], sesi.user["username"]))
    print(GARIS)
    tampilkan_ringkasan(conn, user_id)
    print(GARIS)
    print("1. Catat uang masuk")
    print("2. Catat uang keluar")
    print("3. Lihat semua riwayat")
    print("4. Lihat riwayat uang masuk")
    print("5. Lihat riwayat uang keluar")
    print("6. Hapus transaksi")
    print("7. Logout")
    print("0. Keluar aplikasi")
    pilih = tanya("Pilih menu: ")

    if pilih == "1":
        catat(conn, user_id, trx.JENIS_MASUK)
    elif pilih == "2":
        catat(conn, user_id, trx.JENIS_KELUAR)
    elif pilih == "3":
        tampilkan_riwayat(conn, user_id)
    elif pilih == "4":
        tampilkan_riwayat(conn, user_id, trx.JENIS_MASUK)
    elif pilih == "5":
        tampilkan_riwayat(conn, user_id, trx.JENIS_KELUAR)
    elif pilih == "6":
        tampilkan_riwayat(conn, user_id)
        id_teks = tanya("ID transaksi yang dihapus: ")
        if not id_teks.isdigit():
            print("[GAGAL] ID harus angka.")
        elif trx.hapus(conn, user_id, int(id_teks)):
            print("[OK] Transaksi dihapus.")
        else:
            print("[GAGAL] Transaksi tidak ditemukan.")
    elif pilih == "7":
        sebelumnya = sesi.keluar()
        print("[OK] {} sudah logout.".format(sebelumnya["username"]))
    elif pilih == "0":
        sesi.keluar()
        return False
    else:
        print("Menu tidak dikenal.")
    return True


def main():
    parser = argparse.ArgumentParser(description="Aplikasi Tabungan (terminal)")
    parser.add_argument("--db", default=None, help="lokasi file database SQLite")
    args = parser.parse_args()

    conn = connect(args.db)
    sesi = Sesi(conn)
    try:
        lanjut = True
        while lanjut:
            lanjut = menu_pengguna(sesi) if sesi.aktif else menu_tamu(sesi)
    except KeyboardInterrupt:
        print()
    finally:
        sesi.keluar()
        conn.close()
    print("Terima kasih sudah menabung!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
