"""Sesi login yang disimpan di database.

Berbeda dengan menyimpan sesi di memori proses, cara ini membuat:
- sesi tetap hidup setelah server di-restart atau di-deploy ulang, dan
- semua worker gunicorn melihat sesi yang sama.

Yang disimpan di database adalah hash SHA-256 dari token, bukan tokennya.
Token aslinya hanya ada di cookie milik pengguna.
"""

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

# Umur sesi; bisa diatur lewat variabel lingkungan saat deploy.
UMUR_SESI_DETIK = int(os.environ.get("TABUNGAN_UMUR_SESI", 14 * 24 * 3600))

FORMAT_WAKTU = "%Y-%m-%d %H:%M:%S"


def _sekarang_utc():
    return datetime.now(timezone.utc)


def _teks(waktu):
    return waktu.strftime(FORMAT_WAKTU)


def _hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def buat(conn, user_id, umur_detik=None):
    """Buat sesi baru untuk user_id. Mengembalikan token untuk cookie."""
    token = secrets.token_urlsafe(32)
    sekarang = _sekarang_utc()
    habis = sekarang + timedelta(seconds=umur_detik or UMUR_SESI_DETIK)

    conn.execute(
        "INSERT INTO sesi (token_hash, user_id, csrf, dibuat_pada, kedaluwarsa)"
        " VALUES (?, ?, ?, ?, ?)",
        (_hash(token), user_id, secrets.token_urlsafe(24),
         _teks(sekarang), _teks(habis)),
    )
    conn.commit()
    return token


def ambil(conn, token):
    """Ambil sesi yang masih berlaku beserta data penggunanya, atau None."""
    if not token:
        return None

    baris = conn.execute(
        "SELECT s.token_hash, s.csrf, s.pesan, s.galat, s.kedaluwarsa,"
        " u.id AS user_id, u.username, u.nama"
        " FROM sesi s JOIN users u ON u.id = s.user_id"
        " WHERE s.token_hash = ? AND s.kedaluwarsa > ?",
        (_hash(token), _teks(_sekarang_utc())),
    ).fetchone()

    if baris is None:
        return None

    return {
        "token": token,
        "csrf": baris["csrf"],
        "pesan": baris["pesan"],
        "galat": baris["galat"],
        "user": {
            "id": baris["user_id"],
            "username": baris["username"],
            "nama": baris["nama"],
        },
    }


def perpanjang(conn, token, umur_detik=None):
    """Geser waktu kedaluwarsa, supaya pemakai aktif tidak tiba-tiba logout."""
    habis = _sekarang_utc() + timedelta(seconds=umur_detik or UMUR_SESI_DETIK)
    conn.execute(
        "UPDATE sesi SET kedaluwarsa = ? WHERE token_hash = ?",
        (_teks(habis), _hash(token)),
    )
    conn.commit()


def simpan_pesan(conn, token, pesan=None, galat=None):
    """Simpan pesan sekali pakai yang ditampilkan setelah pengalihan halaman."""
    conn.execute(
        "UPDATE sesi SET pesan = ?, galat = ? WHERE token_hash = ?",
        (pesan, galat, _hash(token)),
    )
    conn.commit()


def ambil_pesan(conn, token):
    """Ambil pesan sekali pakai lalu kosongkan."""
    baris = conn.execute(
        "SELECT pesan, galat FROM sesi WHERE token_hash = ?", (_hash(token),)
    ).fetchone()
    if baris is None:
        return None, None

    if baris["pesan"] or baris["galat"]:
        conn.execute(
            "UPDATE sesi SET pesan = NULL, galat = NULL WHERE token_hash = ?",
            (_hash(token),),
        )
        conn.commit()
    return baris["pesan"], baris["galat"]


def hapus(conn, token):
    """Logout: hapus satu sesi."""
    cur = conn.execute("DELETE FROM sesi WHERE token_hash = ?", (_hash(token),))
    conn.commit()
    return cur.rowcount > 0


def hapus_semua_milik(conn, user_id):
    """Logout dari semua perangkat untuk satu pengguna."""
    cur = conn.execute("DELETE FROM sesi WHERE user_id = ?", (user_id,))
    conn.commit()
    return cur.rowcount


def bersihkan(conn):
    """Buang sesi yang sudah kedaluwarsa."""
    cur = conn.execute(
        "DELETE FROM sesi WHERE kedaluwarsa <= ?", (_teks(_sekarang_utc()),)
    )
    conn.commit()
    return cur.rowcount
